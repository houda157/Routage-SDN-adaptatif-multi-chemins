#!/usr/bin/env python3
"""Replay a recorded controller log through the decision pipeline - NO Mininet needed.
This is how Windows members test detector / cost / optimizer / guard / mitigation.

    python tools/replay.py results/fake/controller.jsonl --variant B5
    python tools/replay.py results/t1/S4/B2/seed1/controller.jsonl --variant B5 --out replay_B5.jsonl

Limits (be honest about them in the report): the replay is OPEN LOOP. Decisions are
computed but the network does not react to them, so the next recorded state is what
happened under the variant that was recorded, not under the one you replay.
Use it to check that your module reacts correctly and in time, not to measure goodput.
"""
import argparse
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp.config import load_variant           # noqa: E402
from sdn_mp.logger import JsonlLogger, read_jsonl  # noqa: E402
from sdn_mp.pipeline import Pipeline             # noqa: E402
from sdn_mp.topo import Topology                 # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--variant", default="B5")
    ap.add_argument("--topo", default="topos/t1.yaml")
    ap.add_argument("--out", default=None, help="write decisions to this JSONL")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    cfg = load_variant(a.variant, {"topology": {"file": a.topo}})
    topo = Topology(a.topo)
    pipe = Pipeline(topo, cfg)
    out = JsonlLogger(a.out) if a.out else None
    stats = Counter()
    t_first = None
    for rec in read_jsonl(a.log, "cycle"):
        state = rec.get("state")
        if not state:
            continue
        t_first = t_first or state["t"]
        dec = pipe.step(state)
        tr = state["t"] - t_first
        stats["cycles"] += 1
        stats["moves"] += len(dec["changes"])
        for ip, act in dec["mitigation"].items():
            stats[f"mitigation_{act}"] += 1
        suspects = {ip: round(s["score"], 2) for ip, s in dec["info"]["scores"].items() if s["suspect"]}
        if not a.quiet and (dec["changes"] or dec["mitigation"] or suspects):
            print(f"t={tr:6.1f}s  moves={len(dec['changes'])}  mitigation={dec['mitigation']}  suspects={suspects}")
        if out:
            out.write("replay", t=state["t"], t_rel=tr, changes=dec["changes"], mitigation=dec["mitigation"],
                      scores=dec["info"]["scores"], link_risk=dec["info"]["link_risk"], timings=dec["timings"])
    print(f"\n{a.variant}: {dict(stats)}")


if __name__ == "__main__":
    main()
