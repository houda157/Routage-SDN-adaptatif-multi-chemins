#!/usr/bin/env python3
"""Quick figures from results/ (owner: M5). Runs anywhere once results/ is copied over.
For the report (all metrics, CI, H1-H6, figures 1-8) use analysis/report.py.

    python analysis/plots.py                       # summary.csv + fig1 into figures/
    python analysis/plots.py --run results/t1/S4/B5/seed1   # time series of one run

Fig 1  legit goodput per variant and scenario (mean, min-max over seeds)
Fig 2  time series of one run: link utilisation, attack score, reroutes, mitigation
Also writes figures/summary.csv (one row per run) for the report tables.
"""
import argparse
import csv
import glob
import json
import os
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sdn_mp.logger import read_jsonl, resolve_jsonl  # noqa: E402

ATTACKER_HOSTS = ("a1", "a2")


def goodput_mbps(run_dir, meta):
    """Mean legit goodput (sum over legit flows) inside the measurement window."""
    lo, hi = meta["warmup_s"], meta["warmup_s"] + meta["duration_s"]
    per_second = defaultdict(float)
    for path in glob.glob(os.path.join(run_dir, "iperf_*.json")):
        host = os.path.basename(path).split("_")[1]
        if host in ATTACKER_HOSTS:
            continue
        try:
            data = json.load(open(path))
        except (json.JSONDecodeError, OSError):
            continue
        start = data.get("start", {}).get("timestamp", {}).get("timesecs")
        for iv in data.get("intervals", []):
            s = iv["sum"]
            t_rel = (start or meta["t_start"]) - meta["t_start"] + s["end"]
            if lo <= t_rel <= hi:
                per_second[int(t_rel)] += s["bits_per_second"] / 1e6
    return sum(per_second.values()) / max(len(per_second), 1)


def controller_counts(run_dir):
    c = defaultdict(int)
    path = resolve_jsonl(os.path.join(run_dir, "controller.jsonl"))
    if path is not None:
        for rec in read_jsonl(path):
            c[rec["type"]] += 1
    return c


def summary(results="results"):
    rows = []
    for meta_path in glob.glob(os.path.join(results, "*", "*", "*", "seed*", "meta.json")):
        run_dir = os.path.dirname(meta_path)
        meta = json.load(open(meta_path))
        cnt = controller_counts(run_dir)
        rows.append({"topo": meta["topo"], "scenario": meta["scenario"], "variant": meta["variant"],
                     "seed": meta["seed"], "goodput_mbps": round(goodput_mbps(run_dir, meta), 3),
                     "reroutes": cnt["reroute"], "mitigations": cnt["mitigation"],
                     "errors": cnt["error"], "run_dir": run_dir})
    return rows


def fig_goodput(rows, outdir):
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["scenario"]][r["variant"]].append(r["goodput_mbps"])
    for sc, variants in sorted(by.items()):
        names = list(variants)
        means = [sum(v) / len(v) for v in variants.values()]
        lo = [m - min(v) for m, v in zip(means, variants.values())]
        hi = [max(v) - m for m, v in zip(means, variants.values())]
        fig, ax = plt.subplots(figsize=(6, 3.5))
        ax.bar(names, means, yerr=[lo, hi], capsize=4, color="#4C72B0")
        ax.set_ylabel("Legit goodput (Mbit/s)")
        ax.set_title(f"{sc}: legit goodput per variant (min-max over seeds)")
        fig.tight_layout()
        fig.savefig(os.path.join(outdir, f"fig1_goodput_{sc}.png"), dpi=200)
        plt.close(fig)


def fig_timeseries(run_dir, outdir):
    """Fig 2: the 3 busiest links, the score of every attacker and of the busiest legit host,
    reroutes (grey) and mitigation actions (red). Works on any topology."""
    from analysis.metrics import load_run
    meta, cfg, topo, roles, names = load_run(run_dir)
    t0 = meta["t_start"]
    ts, util, score, reroutes, mitig = [], defaultdict(list), defaultdict(list), [], []
    recs = list(read_jsonl(os.path.join(run_dir, "controller.jsonl")))
    tot = defaultdict(float)
    for rec in recs:
        if rec["type"] == "cycle" and "state" in rec:
            for lid, l in rec["state"]["links"].items():
                tot[lid] += l["util"]
    busiest = sorted(tot, key=lambda l: -tot[l])[:3]
    legit = [ip for ip, r in roles.items() if r == "legit"]
    watch = [ip for ip, r in roles.items() if r == "attacker"] + legit[:1]
    for rec in recs:
        t = rec["t"] - t0
        if rec["type"] == "cycle" and "state" in rec:
            ts.append(t)
            for lid in busiest:
                util[lid].append(rec["state"]["links"][lid]["util"])
            for ip in watch:
                score[ip].append(rec.get("info", {}).get("scores", {}).get(ip, {}).get("score", 0.0))
        elif rec["type"] == "reroute":
            reroutes.append(t)
        elif rec["type"] == "mitigation":
            mitig.append((t, rec["action"]))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7, 5), sharex=True)
    for lid, v in util.items():
        a1.plot(ts, v, label=f"util {lid}")
    a1.set_ylabel("Utilisation")
    a1.legend(fontsize=8)
    for ip, v in score.items():
        a2.plot(ts, v, label=f"score {ip} ({roles[ip]})")
    for t in reroutes:
        a2.axvline(t, color="grey", alpha=0.2)
    for t, act in mitig:
        a2.axvline(t, color="red", linestyle="--")
        a2.text(t, 1.02, act, color="red", fontsize=7)
    a2.set_ylabel("Attack score")
    a2.set_xlabel("Time from traffic start (s)")
    a2.legend(fontsize=8)
    for ax in (a1, a2):
        ax.axvline(meta["event_t0_s"], color="black", linestyle=":")
    fig.suptitle(f"{meta['topo']} {meta['scenario']} / {meta['variant']} / seed {meta['seed']}")
    fig.tight_layout()
    name = f"fig2_{meta['topo']}_{meta['scenario']}_{meta['variant']}_s{meta['seed']}.png"
    fig.savefig(os.path.join(outdir, name), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="figures")
    ap.add_argument("--run", default=None, help="one run directory for the time series")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.run:
        fig_timeseries(a.run, a.out)
        return
    rows = summary(a.results)
    if not rows:
        sys.exit("no runs found under " + a.results)
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    fig_goodput(rows, a.out)
    print(f"{len(rows)} runs -> {a.out}/summary.csv and fig1_*.png")


if __name__ == "__main__":
    main()
