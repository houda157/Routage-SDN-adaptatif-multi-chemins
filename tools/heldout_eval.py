#!/usr/bin/env python3
"""Report detector metrics only on the model's held-out run IDs.

The rerun repeats the run IDs used to train the deployed model, so most
rerun runs are in-sample. Only the run IDs recorded in ml/model_card.json
("test_run_ids") are held out; detection numbers must come from those.
"""
import json
import math
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from analysis.metrics import run_metrics


def fmt(x):
    if isinstance(x, float):
        return "nan" if math.isnan(x) else "{:.2f}".format(x)
    return str(x)


def main():
    roots = sys.argv[1:] or ["results_rerun_full/nogit"]
    card = json.load(open(os.path.join(REPO, "ml", "model_card.json")))
    tids = card["test_run_ids"]
    for root in roots:
        print("### {} (held-out runs: {})".format(root, len(tids)))
        s4 = []
        present = 0
        for tid in sorted(tids):
            topo, sc, v, s = tid.split("|")
            d = os.path.join(REPO, root, topo, sc, v, "seed" + s)
            if not os.path.isfile(os.path.join(d, "DONE")):
                print("MISSING  {}".format(tid))
                continue
            present += 1
            m = run_metrics(d)
            print("{:22s} detect={:>7s} mitig={:>7s} fp_sus={:>4d} fp_mit={:>2d} "
                  "goodput={:>6s} reroutes={:>7s}".format(
                      tid, fmt(m["detect_delay_s"]), fmt(m["mitigate_delay_s"]),
                      m["fp_suspect_s"], m["fp_mitigations"],
                      fmt(m["goodput_mbps"]), fmt(m["reroutes_per_min"])))
            if sc == "S4":
                s4.append(m)
        print("present {}/{}".format(present, len(tids)))
        if s4:
            def mean(k):
                vals = [x[k] for x in s4
                        if not (isinstance(x[k], float) and math.isnan(x[k]))]
                return sum(vals) / len(vals) if vals else float("nan")
            print("S4 held-out n={}: detect={} mitig={} fp_suspect_s={} fp_mitigations={}".format(
                len(s4), fmt(mean("detect_delay_s")), fmt(mean("mitigate_delay_s")),
                fmt(mean("fp_suspect_s")), fmt(mean("fp_mitigations"))))
        print("")


if __name__ == "__main__":
    main()
