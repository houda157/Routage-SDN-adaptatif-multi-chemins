#!/usr/bin/env python3
"""Replay the B6 feedback logic (sdn_mp/feedback.py) on recorded runs, without Mininet.

For every cycle of controller.jsonl[.gz] the agents' reports are rebuilt from the run's
feedback/<host>.jsonl (the latest report of each agent written before that cycle), so B5 runs,
which never read the agents, can be replayed too. Only feedback.apply() runs: no detector, no
optimizer. Open loop, like tools/replay.py: the paths are the ones of the recorded variant.

    python tools/replay_feedback.py results_after_run/t1/S11
    python tools/replay_feedback.py results_after_run/t1/S11/B6/seed1 --verbose

Prints, per run, the number of cycles where at least one link is marked degraded and the
number of cycles per degraded link.
"""
import argparse
import copy
import glob
import json
import os
import sys
from collections import Counter

import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import feedback                      # noqa: E402
from sdn_mp.config import load_variant          # noqa: E402
from sdn_mp.logger import read_jsonl, resolve_jsonl  # noqa: E402

# fields written by feedback.apply() during the live run: dropped so the replay recomputes them
_DERIVED = ("age", "used", "why", "predicted_ms", "queue_ms", "residual_ms", "z", "degraded",
            "counters_explain")


def load_reports(run_dir):
    recs = []
    for p in glob.glob(os.path.join(run_dir, "feedback", "*.jsonl")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "src" in r and "dst" in r and "t" in r:
                    recs.append(r)
    recs.sort(key=lambda r: r["t"])
    return recs


def replay_run(run_dir, cfg, verbose=False):
    log = resolve_jsonl(os.path.join(run_dir, "controller.jsonl"))
    if log is None:
        return None
    reports = load_reports(run_dir)
    mem, latest, i = {}, {}, 0
    cycles = degraded_cycles = 0
    per_link = Counter()
    t0 = None
    for rec in read_jsonl(log, "cycle"):
        state = rec.get("state")
        if not state:
            continue
        state = copy.deepcopy(state)
        t0 = t0 or state["t"]
        while i < len(reports) and reports[i]["t"] <= state["t"]:
            r = reports[i]
            latest[f"{r['src']}>{r['dst']}"] = r
            i += 1
        state["feedback"] = {k: {f: v for f, v in r.items() if f not in _DERIVED} for k, r in latest.items()}
        for l in state["links"].values():
            l.pop("fb_u", None)
        feedback.apply(state, mem, cfg)
        cycles += 1
        bad = mem.get("fb_degraded", [])
        if bad:
            degraded_cycles += 1
            per_link.update(bad)
            if verbose:
                print(f"  t={state['t'] - t0:6.1f}s degraded={bad}")
    return {"cycles": cycles, "degraded_cycles": degraded_cycles, "per_link": dict(per_link)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+", help="run dirs or folders that contain run dirs")
    ap.add_argument("--variant", default="B6")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a feedback.* value, e.g. --set counter_util_max=0.6")
    ap.add_argument("--summary", action="store_true", help="one line per scenario/variant")
    a = ap.parse_args()
    cfg = load_variant(a.variant)
    for kv in a.set:
        k, v = kv.split("=", 1)
        cfg["feedback"][k] = yaml.safe_load(v)
    runs = []
    for root in a.roots:
        runs += sorted(os.path.dirname(p) for p in glob.glob(os.path.join(root, "**", "meta.json"), recursive=True))
    groups = {}
    for run in runs:
        out = replay_run(run, cfg, a.verbose)
        if out is None:
            continue
        if a.summary:
            g = groups.setdefault(os.path.dirname(run), [])
            g.append(out)
        else:
            print(f"{run}: cycles={out['cycles']} degraded_cycles={out['degraded_cycles']} per_link={out['per_link']}")
    for g, outs in groups.items():
        links = Counter()
        for o in outs:
            links.update(o["per_link"])
        print(f"{g}: runs={len(outs)} degraded_cycles={[o['degraded_cycles'] for o in outs]} per_link={dict(links)}")


if __name__ == "__main__":
    main()
