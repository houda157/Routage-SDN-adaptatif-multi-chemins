#!/usr/bin/env python3
"""Everything the report needs from results/ (owner: M5). Runs anywhere (Windows, Colab).

    python analysis/report.py                       # results/ -> figures/
    python analysis/report.py --results results --out figures

Writes
  figures/runs.csv          one row per run (analysis/metrics.py)
  figures/table.csv         mean and 95 % CI per topo / scenario / variant (report tables)
  figures/hypotheses.md     H1-H6: paired difference per seed, 95 % CI, verdict
  figures/fig1..fig8_*.png  the 8 figures of the plan
Statistics (study section 35): seeds are paired (same seed = same traffic jitter), so a
hypothesis compares variant X and Y seed by seed. Verdict "supported" only when the 95 % CI
of the paired difference excludes 0 in the expected direction; "contradicted" when it excludes
0 the other way; otherwise "inconclusive" (3 seeds give wide intervals: say so in the report).
"""
import argparse
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analysis.metrics import NAN, all_runs, write_csv  # noqa: E402

# t quantile 0.975 for n-1 degrees of freedom (no scipy needed)
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}

ORDER = ["B0", "ECMP", "B1", "B2", "B2-LP", "B3", "B4", "B5", "B5-LGBM", "B6"]
TABLE_METRICS = ["goodput_mbps", "goodput_post_mbps", "rtt_p95_ms", "ping_loss", "outage_s",
                 "reroutes_per_min", "detect_delay_s", "mitigate_delay_s", "fp_suspect_s",
                 "fp_mitigations", "precision", "recall", "exposure", "cycle_p95_ms", "cpu_mean",
                 "rss_max_mb"]

# (id, claim, scenarios, variant X, variant Y, metric, expected sign of X - Y)
HYPOTHESES = [
    ("H1", "B2 raises legit goodput vs B1 under unbalanced load", ["S2", "S3"], "B2", "B1", "goodput_mbps", +1),
    ("H1b", "... without more ping loss", ["S2", "S3"], "B2", "B1", "ping_loss", -1),
    ("H2", "B3 lowers legit exposure to suspect links vs B2", ["S4", "S5"], "B3", "B2", "exposure", -1),
    ("H3", "B4 makes fewer useless reroutes than B3 after a false/short alert", ["S6", "S7"], "B4", "B3", "reroutes_per_min", -1),
    ("H3b", "... and recovers at least as well (goodput after the event)", ["S6", "S7"], "B4", "B3", "goodput_post_mbps", +1),
    ("H4", "B6 lowers RTT p95 under a QoS fault invisible to counters", ["S11"], "B6", "B5", "rtt_p95_ms", -1),
    ("H4b", "... and never mitigates a legit host because of bad feedback", ["S10", "S11"], "B6", "B5", "fp_mitigations", 0),
    ("H5", "targeted mitigation protects legit goodput better than rerouting", ["S4"], "B5", "B3", "goodput_post_mbps", +1),
    ("H6", "control cycle p95 stays below the period Δ", ["S1", "S2", "S4", "S12"], "B6", None, "cycle_p95_ms", None),
    ("A1", "ablation: LP vs greedy, legit goodput", ["S2"], "B2-LP", "B2", "goodput_mbps", +1),
    ("A2", "ablation: LightGBM vs EWMA detector, false positives", ["S4", "S6"], "B5-LGBM", "B5", "fp_suspect_s", -1),
]


def ok(v):
    return isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))


def mean_ci(values):
    v = [x for x in values if ok(x)]
    if not v:
        return NAN, NAN, 0
    m = sum(v) / len(v)
    if len(v) == 1:
        return m, NAN, 1
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
    return m, T975.get(len(v) - 1, 1.96) * sd / math.sqrt(len(v)), len(v)


def group(rows, keys=("topo", "scenario", "variant", "tag")):
    g = defaultdict(list)
    for r in rows:
        g[tuple(r.get(k, "") for k in keys)].append(r)
    return g


def table(rows):
    out = []
    for (topo, sc, var, tag), rs in sorted(group(rows).items()):
        row = {"topo": topo, "scenario": sc, "variant": var, "tag": tag, "runs": len(rs)}
        for m in TABLE_METRICS:
            mu, ci, _ = mean_ci([r.get(m) for r in rs])
            row[m] = mu
            row[m + "_ci95"] = ci
        out.append(row)
    return out


def hypotheses(rows):
    by = {(r["topo"], r["scenario"], r["variant"], r.get("tag", ""), r["seed"]): r for r in rows}
    lines = ["| Id | Claim | Topo / scenario | Metric | X - Y (mean ± 95 % CI) | n | Verdict |",
             "|---|---|---|---|---|---|---|"]
    topos = sorted({r["topo"] for r in rows})
    for hid, claim, scs, x, y, metric, sign in HYPOTHESES:
        for topo in topos:
            for sc in scs:
                seeds = sorted({k[4] for k in by if k[:4] == (topo, sc, x, "")})
                if not seeds:
                    continue
                if y is None:      # absolute check (H6): p95 cycle time vs Δ
                    vals = [by[(topo, sc, x, "", s)].get(metric) for s in seeds]
                    mu, ci, n = mean_ci(vals)
                    delta_ms = 1000.0
                    verdict = "supported" if ok(mu) and mu + (ci if ok(ci) else 0) < delta_ms else "check"
                    lines.append(f"| {hid} | {claim} | {topo} {sc} | {metric} ({x}) | {mu:.2f} ± {ci:.2f} ms vs Δ = {delta_ms:.0f} ms | {n} | {verdict} |")
                    continue
                diffs = [by[(topo, sc, x, "", s)].get(metric) - by[(topo, sc, y, "", s)].get(metric)
                         for s in seeds if (topo, sc, y, "", s) in by
                         and ok(by[(topo, sc, x, "", s)].get(metric)) and ok(by[(topo, sc, y, "", s)].get(metric))]
                if not diffs:
                    continue
                mu, ci, n = mean_ci(diffs)
                if sign == 0:
                    verdict = "supported" if all(abs(d) < 1e-9 for d in diffs) and \
                        all(by[(topo, sc, x, "", s)].get(metric) == 0 for s in seeds) else "contradicted"
                elif not ok(ci):
                    verdict = "inconclusive (1 seed)"
                else:
                    lo, hi = mu - ci, mu + ci
                    if (sign > 0 and lo > 0) or (sign < 0 and hi < 0):
                        verdict = "supported"
                    elif (sign > 0 and hi < 0) or (sign < 0 and lo > 0):
                        verdict = "contradicted"
                    else:
                        verdict = "inconclusive"
                cis = f"{ci:.3g}" if ok(ci) else "n/a"
                lines.append(f"| {hid} | {claim} | {topo} {sc} | {metric} ({x} - {y}) | {mu:.3g} ± {cis} | {n} | {verdict} |")
    return "\n".join(lines) + "\n"


# ---------------- figures ----------------
def _bars(ax, rows, metric, title, ylabel):
    g = defaultdict(list)
    for r in rows:
        if not r.get("tag"):
            g[r["variant"]].append(r.get(metric))
    names = [v for v in ORDER if v in g] + sorted(v for v in g if v not in ORDER)
    stats = [mean_ci(g[n]) for n in names]
    ax.bar(names, [s[0] for s in stats], yerr=[0 if not ok(s[1]) else s[1] for s in stats],
           capsize=4, color="#3B6E8F")
    ax.set_title(title, fontsize=9)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", labelrotation=30, labelsize=8)


def fig_per_scenario(rows, out, metric, fname, ylabel):
    for (topo, sc), rs in sorted(group(rows, ("topo", "scenario")).items()):
        fig, ax = plt.subplots(figsize=(6, 3.4))
        _bars(ax, rs, metric, f"{topo} {sc}: {ylabel} (mean, 95 % CI over seeds)", ylabel)
        fig.tight_layout()
        fig.savefig(os.path.join(out, f"{fname}_{topo}_{sc}.png"), dpi=200)
        plt.close(fig)


def fig_scatter(rows, out, xm, ym, scenarios, fname, xlabel, ylabel, title):
    pts = defaultdict(list)
    for r in rows:
        if r["scenario"] in scenarios and not r.get("tag") and ok(r.get(xm)) and ok(r.get(ym)):
            pts[r["variant"]].append((r[xm], r[ym]))
    if not pts:
        return
    fig, ax = plt.subplots(figsize=(5.5, 4))
    for v in [v for v in ORDER if v in pts] + [v for v in pts if v not in ORDER]:
        xs, ys = zip(*pts[v])
        ax.scatter(xs, ys, label=v, s=28)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(out, fname + ".png"), dpi=200)
    plt.close(fig)


def fig_scale(rows, out):
    g = defaultdict(list)
    for r in rows:
        if ok(r.get("cycle_p95_ms")):
            g[(r["variant"], r["n_switches"])].append(r["cycle_p95_ms"])
    if not g:
        return
    fig, ax = plt.subplots(figsize=(5.5, 4))
    for v in sorted({k[0] for k in g}, key=lambda v: ORDER.index(v) if v in ORDER else 99):
        xs = sorted(n for (vv, n) in g if vv == v)
        ax.plot(xs, [mean_ci(g[(v, n)])[0] for n in xs], marker="o", label=v)
    ax.set_xlabel("Switches in the topology")
    ax.set_ylabel("Control cycle p95 (ms)")
    ax.set_title("H6: decision time vs graph size", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig7_scale.png"), dpi=200)
    plt.close(fig)


def fig_sensitivity(rows, out):
    """Runs tagged by tools/sweep.py: tag = '<param>=<value>'. One panel per parameter."""
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        tag = r.get("tag") or ""
        if "=" in tag:
            p, v = tag.split("=", 1)
            try:
                g[p][float(v)].append(r)
            except ValueError:
                continue
    if not g:
        return
    n = len(g)
    fig, axes = plt.subplots(1, n, figsize=(3.2 * n, 3.2), squeeze=False)
    for ax, (p, vals) in zip(axes[0], sorted(g.items())):
        xs = sorted(vals)
        ax.plot(xs, [mean_ci([r["goodput_mbps"] for r in vals[x]])[0] for x in xs], "o-", label="goodput")
        ax.set_xlabel(p.split(".")[-1])
        ax.set_ylabel("Legit goodput (Mbit/s)")
        ax2 = ax.twinx()
        ax2.plot(xs, [mean_ci([r["reroutes_per_min"] for r in vals[x]])[0] for x in xs], "s--",
                 color="#C0504D", label="reroutes/min")
        ax2.set_ylabel("Reroutes / min", color="#C0504D")
        ax.set_title(p, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig8_sensitivity.png"), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="figures")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows = all_runs(a.results)
    if not rows:
        sys.exit(f"no finished runs under {a.results}")
    write_csv(rows, os.path.join(a.out, "runs.csv"))
    write_csv(table(rows), os.path.join(a.out, "table.csv"))
    with open(os.path.join(a.out, "hypotheses.md"), "w", encoding="utf-8") as f:
        f.write(hypotheses(rows))
    base = [r for r in rows if not r.get("tag")]
    fig_per_scenario(base, a.out, "goodput_mbps", "fig1_goodput", "Legit goodput (Mbit/s)")
    fig_per_scenario(base, a.out, "rtt_p95_ms", "fig3_rtt_p95", "RTT p95 (ms)")
    fig_scatter(base, a.out, "reroutes_per_min", "goodput_mbps", ["S1", "S2", "S6", "S7"], "fig4_stability",
                "Reroutes per minute", "Legit goodput (Mbit/s)", "Stability: changed routes vs goodput")
    fig_scatter(rows, a.out, "fp_suspect_s", "detect_delay_s", ["S4", "S5", "S6", "S7"], "fig5_detection",
                "False positives (legit source-seconds)", "Detection delay (s)", "Detection: FPR vs protection delay")
    fig_scatter(base, a.out, "exposure", "goodput_post_mbps", ["S4", "S5"], "fig6_risk_tradeoff",
                "Legit exposure to attack links", "Legit goodput after attack (Mbit/s)", "Goodput vs risk")
    fig_scale(rows, a.out)
    fig_sensitivity(rows, a.out)
    print(f"{len(rows)} runs -> {a.out}/ (runs.csv, table.csv, hypotheses.md, figures)")
    print("Time series of one run (fig2): python analysis/plots.py --run <run dir>")


if __name__ == "__main__":
    main()
