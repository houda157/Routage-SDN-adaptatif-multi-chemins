"""Train the learned RTT model used by feedback.predictor=learned.

Reads recorded runs (controller.jsonl + feedback/*.jsonl), rebuilds the SAME
features feedback.py computes live (window-max utilisation over both directions
of the path, current bps, hops, jitter p95-p50, loss), fits a RandomForest on the
nominal scenarios, and saves a joblib model. Prints MAE per scenario.

    python3 tools/train_learned_rtt.py --results results_rerun_full/aa381ce/t1 \
        --out models/learned_rtt.joblib
"""
import argparse
import bisect
import gzip
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sdn_mp.learned_rtt import feature_vector  # noqa: E402


def read_jsonl(path):
    if not os.path.exists(path) and os.path.exists(path + ".gz"):
        path = path + ".gz"
    if not os.path.exists(path):
        return []
    op = gzip.open if path.endswith(".gz") else open
    out = []
    with op(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def lid(a, b):
    return f"{a}-{b}"


def window_util(by_lid, lid_, t_end, fb, dt, cur):
    t_start = t_end - fb["window_s"]
    vals = [u for t, u in by_lid.get(lid_, []) if t_start < t <= t_end + dt]
    return max(vals) if vals else cur


def load_run(root, scen, var, seed, fb):
    d = os.path.join(root, scen, var, f"seed{seed}")
    meta_p = os.path.join(d, "meta.json")
    if not os.path.exists(meta_p):
        return []
    meta = json.load(open(meta_p, encoding="utf-8"))
    t_start = meta["t_start"]
    cycles = []
    for r in read_jsonl(os.path.join(d, "controller.jsonl")):
        s = r.get("state")
        if s:
            cycles.append((s["t"], s))
    cycles.sort(key=lambda x: x[0])
    cts = [c[0] for c in cycles]
    by_lid = {}
    for t, s in cycles:
        for lid_, lk in (s.get("links") or {}).items():
            by_lid.setdefault(lid_, []).append((t, float(lk.get("util") or 0.0)))
    reports = []
    fdir = os.path.join(d, "feedback")
    if os.path.isdir(fdir):
        for name in os.listdir(fdir):
            if name.endswith(".jsonl") or name.endswith(".jsonl.gz"):
                for r in read_jsonl(os.path.join(fdir, name)):
                    if "rtt_p50_ms" in r and "src" in r and "dst" in r:
                        reports.append(r)
    reports.sort(key=lambda r: r["t"])
    out = []
    for r in reports:
        i = bisect.bisect_right(cts, r["t"]) - 1
        if i < 0:
            continue
        s = cycles[i][1]
        path = None
        for fl in (s.get("flows") or {}).values():
            if fl.get("src") == r["src"] and fl.get("dst") == r["dst"] and fl.get("path"):
                if fl.get("proto") == 1:
                    path = fl["path"]; break
                path = path or fl["path"]
        if not path or len(path) < 2:
            continue
        links = [lid(path[j], path[j + 1]) for j in range(len(path) - 1)]
        dlinks = []
        for l in links:
            u_, v_ = l.split("-", 1)
            dlinks += [l, lid(v_, u_)]
        dt = float(s.get("dt", 1.0))
        utils, bps = [], []
        for dl in dlinks:
            lk = (s.get("links") or {}).get(dl)
            if lk is None:
                continue
            utils.append(window_util(by_lid, dl, r["t"], fb, dt, float(lk.get("util") or 0.0)))
            bps.append(float(lk.get("bps") or 0.0) / 1e6)
        if not utils:
            continue
        p50 = float(r["rtt_p50_ms"])
        p95 = float(r.get("rtt_p95_ms", p50))
        feats = feature_vector(utils, bps, len(links), p95 - p50, r.get("loss"))
        out.append((feats, p50, scen, seed))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results_rerun_full/aa381ce/t1")
    ap.add_argument("--out", default="models/learned_rtt.joblib")
    ap.add_argument("--variant", default="B6")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--train", nargs="+", default=["S1", "S2"])
    ap.add_argument("--test", nargs="+", default=["S4", "S10", "S11"])
    a = ap.parse_args()

    from sdn_mp.config import load_variant
    fb = load_variant(a.variant)["feedback"]

    root = a.results
    if not os.path.isabs(root):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), root)
    data = []
    for scen in list(a.train) + list(a.test):
        for seed in a.seeds:
            data.extend(load_run(root, scen, a.variant, seed, fb))
    print(f"samples: {len(data)}")

    train = [s for s in data if s[2] in a.train]
    X = np.array([s[0] for s in train]); y = np.array([s[1] for s in train])
    from sklearn.ensemble import RandomForestRegressor
    model = RandomForestRegressor(n_estimators=300, max_depth=6, random_state=0, n_jobs=-1)
    model.fit(X, y)
    for scen in list(a.train) + list(a.test):
        rows = [s for s in data if s[2] == scen]
        if not rows:
            continue
        pred = model.predict(np.array([s[0] for s in rows]))
        mae = float(np.mean([abs(p - s[1]) for p, s in zip(pred, rows)]))
        print(f"  {scen}: MAE {mae:.1f} ms  n={len(rows)}")

    out = a.out
    if not os.path.isabs(out):
        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    import joblib
    joblib.dump(model, out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
