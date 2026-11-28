#!/usr/bin/env python3
"""Sensitivity analysis (owner: M5), study section 36. One parameter at a time, the others
stay at their default, so each curve shows the effect of ONE knob.

Online (Linux, Mininet), after the main campaign:
    sudo ./venv/bin/python tools/sweep.py --list              # what would run, and how long
    sudo ./venv/bin/python tools/sweep.py                     # run everything (resumable)
    sudo ./venv/bin/python tools/sweep.py --only guard.hysteresis_rel
  -> results/<topo>/<scenario>/<variant>@<param>=<value>/seed1/, read by analysis/report.py (fig 8)

Offline (anywhere, no Mininet), detector knobs only, on ONE recorded attack run:
    python tools/sweep.py --offline results/t1/S4/B5/seed1
  -> figures/sensitivity_offline.csv: detection delay and false positives per value.
  Valid for the detector only: the replay is open loop, the network does not react.
"""
import argparse
import csv
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

# param -> (scenario, variant, values). Defaults are in config/default.yaml.
GRID = {
    "cost.alpha_delay":        ("S2", "B4", [0.5, 1.0, 2.0]),
    "cost.beta_congestion":    ("S2", "B4", [1.0, 2.0, 4.0]),
    "cost.chi_loss":           ("S2", "B4", [0.5, 1.0, 2.0]),
    "cost.lambda_risk":        ("S4", "B5", [1.0, 3.0, 6.0]),
    "detector.ewma_tau_up_s":  ("S4", "B5", [1.0, 2.0, 4.0]),
    "detector.ewma_tau_down_s": ("S7", "B5", [5.0, 15.0, 30.0]),
    "guard.hysteresis_rel":    ("S6", "B4", [0.05, 0.15, 0.3]),
    "controller.k_paths":      ("S2", "B4", [2, 3, 4]),
    "controller.rho":          ("S2", "B4", [0.7, 0.85, 0.95]),
    "controller.delta_s":      ("S2", "B5", [0.5, 1.0, 2.0]),
    "detector.lgbm_trigger":   ("S4", "B5-LGBM", [0.2, 0.4, 0.6]),
}
OFFLINE = {k: v[2] for k, v in GRID.items() if k.startswith("detector.") and "lgbm" not in k}
OFFLINE.update({"detector.z_alert": [3.0, 4.0, 6.0], "detector.alert_threshold": [0.4, 0.6, 0.8],
                "detector.min_rel_spread": [0.1, 0.3, 0.5]})
MIN_PER_RUN = 2.5


def set_in(d, key, val):
    parts = key.split(".")
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = val


def online(a):
    jobs = []
    for param, (sc, var, values) in GRID.items():
        if a.only and param != a.only:
            continue
        for v in values:
            for seed in a.seeds:
                jobs.append([sys.executable, "run.py", "--topo", a.topo, "--scenario", sc, "--variant", var,
                             "--seed", str(seed), "--set", f"{param}={v}", "--tag", f"{param}={v}"])
    print(f"{len(jobs)} runs, about {len(jobs) * MIN_PER_RUN / 60:.1f} h (finished runs are skipped)")
    if a.list:
        for j in jobs:
            print(" ".join(j[1:]))
        return
    for j in jobs:
        r = subprocess.run(j, cwd=REPO)
        if r.returncode:
            with open(os.path.join(REPO, "results", "failed.txt"), "a") as f:
                f.write("sweep " + " ".join(j[1:]) + "\n")


def offline(a):
    import json

    import yaml

    from sdn_mp.config import load_config
    from sdn_mp.detector import Detector
    from sdn_mp.logger import read_jsonl
    from sdn_mp.topo import Topology

    run = a.offline
    meta = json.load(open(os.path.join(run, "meta.json")))
    base = yaml.safe_load(open(os.path.join(run, "config.yaml")))
    topo = Topology(base["topology"]["file"])
    roles = {h["ip"]: h["role"] for h in topo.hosts.values()}
    attack = min((e["t_rel"] for e in meta.get("events", []) if e["label"].startswith("attack")),
                 default=meta["event_t0_s"])
    states = [r["state"] for r in read_jsonl(os.path.join(run, "controller.jsonl"), "cycle") if r.get("state")]
    rows = []
    for param, values in OFFLINE.items():
        for v in values:
            cfg = load_config(os.path.join(run, "config.yaml"))
            set_in(cfg, param, v)
            det = Detector(cfg)
            first, fp = None, 0
            for st in states:
                q = min((l["q"] for l in st["links"].values() if l["up"]), default=1.0)
                t = st["t"] - meta["t_start"]
                for ip, s in det.update(st, q).items():
                    if not s["suspect"]:
                        continue
                    if roles.get(ip) == "attacker" and t >= attack and first is None:
                        first = t
                    elif roles.get(ip) == "legit":
                        fp += 1
            rows.append({"param": param, "value": v, "detect_delay_s": None if first is None else round(first - attack, 2),
                         "fp_suspect_s": fp})
            print(f"{param:28s} {v:>6}  delay={rows[-1]['detect_delay_s']}  fp={fp}")
    os.makedirs(os.path.join(REPO, "figures"), exist_ok=True)
    out = os.path.join(REPO, "figures", "sensitivity_offline.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("->", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topo", default="topos/t1.yaml")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1])
    ap.add_argument("--only", default=None, help="one parameter of the grid")
    ap.add_argument("--list", action="store_true", help="print the runs, do not start them")
    ap.add_argument("--offline", metavar="RUN_DIR", default=None)
    a = ap.parse_args()
    if a.offline:
        offline(a)
    else:
        if os.geteuid() != 0 and not a.list:
            sys.exit("online sweep needs sudo (Mininet); use --list or --offline")
        online(a)


if __name__ == "__main__":
    main()
