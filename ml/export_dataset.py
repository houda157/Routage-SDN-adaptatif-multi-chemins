#!/usr/bin/env python3
"""Labelled dataset from OUR Mininet runs (owner: M2). Runs anywhere once results/ is copied.

    python ml/export_dataset.py                       # results/ -> ml/data/local.csv
    python ml/export_dataset.py --results results --out ml/data/local.csv

One row = one source IP during one control cycle, with EXACTLY the features the controller
computes (config detector.features, same names, same units), so a model trained here runs
unchanged in sdn_mp/detector.py. Label = 1 when the source is an attacker of the topology
(role: attacker) AND its attack is running (from the attack events in meta.json), else 0.
Rows from the warm-up are kept (label 0) but flagged, so they can be dropped.
Columns: topo, scenario, variant, seed, t_rel, ip, role, <features...>, n_flows, label, warmup
Split by SCENARIO or SEED in train.py, never random rows (consecutive seconds leak).
"""
import argparse
import csv
import glob
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import yaml  # noqa: E402

from sdn_mp.config import load_config  # noqa: E402
from sdn_mp.logger import read_jsonl   # noqa: E402
from sdn_mp.topo import Topology       # noqa: E402

FEATURES = load_config()["detector"]["features"]


def attack_windows(meta, names_by_host):
    """{attacker host: [(start, end)]} from labels like 'attack a1 1000pps'."""
    total = meta["warmup_s"] + meta["duration_s"]
    out = {}
    for e in meta.get("events", []):
        parts = e.get("label", "").split()
        if len(parts) >= 2 and parts[0] == "attack" and names_by_host.get(parts[1]) == "attacker":
            out.setdefault(parts[1], []).append((e["t_rel"], total))
    return out


def rows_of_run(run_dir):
    meta = json.load(open(os.path.join(run_dir, "meta.json")))
    cfg = yaml.safe_load(open(os.path.join(run_dir, "config.yaml")))
    topo = Topology(cfg["topology"]["file"])
    role = {h["ip"]: h["role"] for h in topo.hosts.values()}
    host_of = {h["ip"]: n for n, h in topo.hosts.items()}
    windows = attack_windows(meta, {n: h["role"] for n, h in topo.hosts.items()})
    for rec in read_jsonl(os.path.join(run_dir, "controller.jsonl"), "cycle"):
        st = rec.get("state")
        if not st:
            continue
        t = st["t"] - meta["t_start"]
        for ip, src in st["sources"].items():
            r = role.get(ip, "unknown")
            on = any(a <= t <= b for a, b in windows.get(host_of.get(ip), []))
            row = {"topo": meta["topo"], "scenario": meta["scenario"], "variant": meta["variant"],
                   "seed": meta["seed"], "t_rel": round(t, 2), "ip": ip, "role": r}
            row.update({f: src.get(f, 0.0) for f in FEATURES})
            row["n_flows"] = src.get("n_flows", 0)
            row["label"] = int(r == "attacker" and on)
            row["warmup"] = int(t < cfg["detector"]["zscore_warmup_s"])
            yield row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="ml/data/local.csv")
    a = ap.parse_args()
    runs = [os.path.dirname(p) for p in glob.glob(os.path.join(a.results, "**", "meta.json"), recursive=True)
            if os.path.exists(os.path.join(os.path.dirname(p), "DONE"))]
    # smoke runs reuse the campaign keys and would bias the training set (same as analysis/metrics.py)
    runs = [r for r in runs if "smoke" not in os.path.relpath(r, a.results).split(os.sep)]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    n = pos = 0
    with open(a.out, "w", newline="") as f:
        w = None
        for run in sorted(runs):
            for row in rows_of_run(run):
                if w is None:
                    w = csv.DictWriter(f, fieldnames=list(row))
                    w.writeheader()
                w.writerow(row)
                n += 1
                pos += row["label"]
    print(f"{len(runs)} runs -> {n} rows ({pos} attack rows) -> {a.out}")


if __name__ == "__main__":
    main()
