#!/usr/bin/env python3
"""Summarize the S11 feedback A/B: B5 control, B6 static predictor, B6 queue-aware."""
import csv
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from analysis.metrics import run_metrics  # noqa: E402

LEGIT = {"10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4", "10.0.0.200"}
LINK = "s2-s6"


def cycles(d):
    with open(os.path.join(d, "controller.jsonl")) as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("type") == "cycle":
                yield r


def share(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    t_ev = next(e["t_rel"] for e in meta["events"] if e["label"].startswith("netem"))
    acc = {"before": [0, 0], "after": [0, 0]}
    for r in cycles(d):
        t = r["t"] - meta["t_start"]
        k = "before" if t < t_ev else "after" if t >= t_ev + 15 else None
        if k is None:
            continue
        for f in (r.get("state") or {}).get("flows", {}).values():
            p = f.get("path") or []
            if f.get("src") in LEGIT - {"10.0.0.200"}:
                acc[k][0] += 1
                acc[k][1] += LINK in {f"{p[i]}-{p[i + 1]}" for i in range(len(p) - 1)}
    return {k: (b / a if a else float("nan")) for k, (a, b) in acc.items()}, t_ev, meta


def fb_stats(d):
    why = Counter()
    used = degraded = counters = 0
    first_after = None
    deg_cycles = 0
    max_u = 0.0
    t_start = None
    for r in cycles(d):
        if t_start is None:
            t_start = r["t"]
        st = r.get("state") or {}
        info = r.get("info") or {}
        if info.get("feedback_degraded"):
            deg_cycles += 1
            if first_after is None:
                first_after = r["t"]
        for rec in (st.get("feedback") or {}).values():
            if not rec.get("used"):
                continue
            used += 1
            why[rec.get("why")] += 1
            degraded += bool(rec.get("degraded"))
            counters += bool(rec.get("counters_explain"))
        for lk in (st.get("links") or {}).values():
            if isinstance(lk, dict):
                max_u = max(max_u, float(lk.get("fb_u") or 0.0))
    return {
        "fb_records": used,
        "fb_degraded": degraded,
        "fb_counters": counters,
        "fb_deg_cycles": deg_cycles,
        "fb_max_u": max_u,
        "fb_first_t": first_after,
        "t_start": t_start,
        "fb_why": dict(why),
    }


def main():
    out_root = sys.argv[1] if len(sys.argv) > 1 else "results_ab"
    seeds = [int(x) for x in (sys.argv[2].split(",") if len(sys.argv) > 2 else "4,5,6")]
    base = os.path.join(ROOT, out_root, "t1", "S11")
    arms = [("B5", "B5"), ("B6-legacy", "B6@legacy"),
            ("B6-static", "B6@static"), ("B6-queue", "B6@queue")]
    rows = []
    for seed in seeds:
        for label, path in arms:
            d = os.path.join(base, path, f"seed{seed}")
            m = run_metrics(d)
            s, t_ev, meta = share(d)
            f = fb_stats(d)
            rows.append({
                "seed": seed, "arm": label,
                "goodput": m["goodput_mbps"],
                "rtt_p95": m["rtt_p95_ms"],
                "ping_loss": m["ping_loss"],
                "reroutes": m["reroutes_per_min"],
                "cycle_p95": m["cycle_p95_ms"],
                "share_before": s["before"],
                "share_after": s["after"],
                "share_drop_pct": (s["before"] - s["after"]) / s["before"] * 100,
                "fb_records": f["fb_records"],
                "fb_degraded": f["fb_degraded"],
                "fb_counters": f["fb_counters"],
                "fb_deg_cycles": f["fb_deg_cycles"],
                "fb_max_u": f["fb_max_u"],
                "fb_first_s": (f["fb_first_t"] - f["t_start"]) if f["fb_first_t"] else None,
                "event_s": t_ev,
                "why": f["fb_why"],
            })
    out = os.path.join(ROOT, out_root, "ab_metrics.csv")
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in rows[0] if k != "why"])
        w.writeheader()
        for r in rows:
            w.writerow({k: v for k, v in r.items() if k != "why"})
    print(f"wrote {out}")
    print(f"{'seed':>4} {'arm':10} {'gp':>6} {'rtt95':>7} {'rr/min':>7} {'cyc95':>7} "
          f"{'share':>13} {'drop%':>6} {'degcyc':>6} {'maxU':>5} {'first':>6}")
    for r in rows:
        print(f"{r['seed']:>4} {r['arm']:10} {r['goodput']:6.2f} {r['rtt_p95']:7.1f} "
              f"{r['reroutes']:7.1f} {r['cycle_p95']:7.1f} "
              f"{r['share_before']:.2f}->{r['share_after']:.2f} {r['share_drop_pct']:6.1f} "
              f"{r['fb_deg_cycles']:6d} {r['fb_max_u']:5.2f} "
              f"{r['fb_first_s'] if r['fb_first_s'] is not None else -1:6.1f}")
        print(f"     why={r['why']}")


if __name__ == "__main__":
    main()
