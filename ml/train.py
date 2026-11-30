#!/usr/bin/env python3
"""Train the stage-2 LightGBM detector (owner: M2), variant B5-LGBM, study sections 9, 28.

    python ml/export_dataset.py                                  # our runs -> ml/data/local.csv
    python ml/train.py                                           # -> ml/model.pkl + ml/model_card.json
    python ml/train.py --test-public ml/data/insdn_features.csv  # + out-of-domain test

Split (no leakage, section 9): by default the model is trained on every scenario EXCEPT
--holdout (default S7, the pulsing attack it never saw) and tested on it; warm-up rows are
dropped. --split seed instead trains on seeds 1-2 and tests on seed 3.
--split runs holds out --test-frac (default 1/8) of the RUNS (topo/scenario/variant/seed), drawn
per scenario with --seed so the test runs keep the scenario mix of the training runs; rows of
one run are never on both sides:

    python ml/train.py --split runs --test-frac 0.125 --seed 0
    python ml/train.py --split runs --drop-features src_diversity,pkt_per_flow,pkt_rate

--drop-features trains without the listed columns (study of feature dependence). Such a model
does not match config detector.features, so it is for analysis only, not for the controller.
Reported: precision, recall, FPR, PR-AUC, Brier score, ECE (calibration), inference time per
row, model size. The model is a pickled LGBMClassifier whose feature order is
config detector.features; sdn_mp/detector.py loads it when detector.type = lgbm.
"""
import argparse
import hashlib
import json
import os
import pickle
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from sdn_mp.config import load_config  # noqa: E402
from ml.inference import Calibrator  # noqa: E402

FEATURES = load_config()["detector"]["features"]


def ece(y, p, bins=10):
    import numpy as np
    y, p = np.asarray(y), np.asarray(p)
    e = 0.0
    for b in range(bins):
        m = (p >= b / bins) & (p < (b + 1) / bins if b < bins - 1 else p <= 1.0)
        if m.any():
            e += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(e)


def evaluate(model, X, y, threshold=0.5, calibrator=None):
    import numpy as np
    from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix
    t = time.perf_counter()
    p = model.predict_proba(X)[:, 1]
    per_row_us = (time.perf_counter() - t) / max(len(X), 1) * 1e6
    if calibrator is not None:
        p = calibrator.transform(p)
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    out = {"rows": int(len(y)), "positives": int(np.sum(y)),
           "precision": float(tp / (tp + fp)) if tp + fp else None,
           "recall": float(tp / (tp + fn)) if tp + fn else None,
           "fpr": float(fp / (fp + tn)) if fp + tn else None,
           "brier": float(brier_score_loss(y, p)), "ece": ece(y, p),
           "inference_us_per_row": round(per_row_us, 2)}
    out["pr_auc"] = float(average_precision_score(y, p)) if 0 < np.sum(y) < len(y) else None
    return out


def environment():
    """Library versions the model is pickled with: the controller machine must unpickle it with
    compatible ones (requirements.txt only gives lower bounds)."""
    import platform
    from importlib.metadata import PackageNotFoundError, version
    env = {"python": platform.python_version()}
    for pkg in ("lightgbm", "scikit-learn", "numpy", "pandas"):
        try:
            env[pkg] = version(pkg)
        except PackageNotFoundError:
            env[pkg] = None
    return env


def build_model(seed, scale_pos_weight):
    import lightgbm as lgb
    return lgb.LGBMClassifier(n_estimators=200, num_leaves=15, learning_rate=0.05, min_child_samples=20,
                              scale_pos_weight=scale_pos_weight, random_state=seed, verbose=-1)


def _group_key(df):
    return (df["topo"].astype(str) + "|" + df["scenario"].astype(str) + "|"
            + df["variant"].astype(str) + "|" + df["seed"].astype(str))


def split_runs(df, test_frac, seed):
    """Grouped, scenario-stratified run split: True for the rows of the test runs.

    Each scenario gives test_frac of its runs (largest-remainder rounding so the total is
    round(n_runs * test_frac)); runs are drawn at random with `seed`. Whole runs only.
    """
    import numpy as np
    rng = np.random.default_rng(seed)
    gk = _group_key(df)
    runs = df.assign(_gk=gk).groupby("_gk")["scenario"].first()
    by_scn = {s: sorted(r.index) for s, r in runs.groupby(runs)}
    quota = {s: len(r) * test_frac for s, r in by_scn.items()}
    n = {s: int(q) for s, q in quota.items()}
    left = int(round(len(runs) * test_frac)) - sum(n.values())
    order = sorted(quota, key=lambda s: (-(quota[s] - n[s]), rng.random()))
    for s in order[:max(left, 0)]:
        n[s] += 1
    test = set()
    for s, r in by_scn.items():
        test.update(rng.permutation(r)[:n[s]])
    return gk.isin(test)


def split_calibration(df):
    """Grouped calibration split: one whole seed if possible, else ~20 % of runs by stable hash.

    Never split rows: consecutive seconds of the same run leak into each other (section 9).
    """
    if df["seed"].nunique() >= 2:
        last = sorted(df["seed"].unique())[-1]
        return df["seed"] == last
    gk = _group_key(df)
    return gk.map(lambda s: int(hashlib.md5(s.encode()).hexdigest(), 16) % 5 == 0)


def choose_calibrator(base, cal_df, method):
    """Fit the calibrator on held-out runs; `auto` picks none/isotonic/platt by GROUPED CV.

    Calibration can HURT when the raw scores are already well calibrated, so a method is kept
    only if it lowers the out-of-fold ECE by at least 10 %; otherwise we fall back to identity.
    """
    p = base.predict_proba(cal_df[FEATURES])[:, 1]
    y = cal_df["label"].values
    if method != "auto":
        return Calibrator.fit(p, y, method)
    gk = _group_key(cal_df)
    fold = gk.map(lambda s: int(hashlib.md5(s.encode()).hexdigest(), 16) % 4).values

    def cv_ece(m):
        es = []
        for k in range(4):
            msk = fold == k
            if not msk.any() or msk.all() or len(set(y[~msk])) < 2:
                continue
            c = Calibrator.fit(p[~msk], y[~msk], m)
            es.append(ece(y[msk], c.transform(p[msk])))
        return sum(es) / len(es) if es else float("inf")

    best_e, best_m = cv_ece("none"), "none"
    for m in ("isotonic", "platt"):
        e = cv_ece(m)
        if e < best_e * 0.9:
            best_e, best_m = e, m
    return Calibrator.fit(p, y, best_m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="ml/data/local.csv")
    ap.add_argument("--split", choices=["scenario", "seed", "runs"], default="scenario")
    ap.add_argument("--holdout", default="S7", help="scenario kept for the test (split=scenario)")
    ap.add_argument("--test-public", default=None, help="converted InSDN / CIC CSV (ml/convert_public.py)")
    ap.add_argument("--test-frac", type=float, default=0.125, help="share of runs tested (split=runs)")
    ap.add_argument("--drop-features", default="", help="comma list of features left out")
    ap.add_argument("--out", default="ml/model.pkl")
    ap.add_argument("--seed", type=int, default=1, help="model seed, and run draw for split=runs")
    ap.add_argument("--calibration", choices=["auto", "isotonic", "platt", "none"], default="none",
                    help="probability calibration; 'none' because the raw score is already "
                         "well calibrated here (isotonic/platt raise the S7 ECE)")
    a = ap.parse_args()
    global FEATURES
    drop = [f.strip() for f in a.drop_features.split(",") if f.strip()]
    unknown = sorted(set(drop) - set(FEATURES))
    if unknown:
        sys.exit(f"--drop-features: unknown feature(s) {unknown}; known: {FEATURES}")
    FEATURES = [f for f in FEATURES if f not in drop]

    import pandas as pd

    df = pd.read_csv(a.data)
    df = df[df["warmup"] == 0]
    if a.split == "scenario":
        test_mask = df["scenario"] == a.holdout
        if not test_mask.any():
            sys.exit(f"no rows for holdout scenario {a.holdout}; use --holdout or --split seed")
    elif a.split == "runs":
        if not 0 < a.test_frac < 1:
            sys.exit("--test-frac must be in (0, 1)")
        test_mask = split_runs(df, a.test_frac, a.seed)
    else:
        test_mask = df["seed"] == df["seed"].max()
    tr, te = df[~test_mask], df[test_mask]
    if tr["label"].nunique() < 2:
        sys.exit("the training part has only one class: add attack runs (S4, S5, S7) to results/")
    pos = max(int(tr["label"].sum()), 1)
    weight = (len(tr) - pos) / pos

    # ---- calibrator: fit on held-out RUNS, never on the test split ----
    cal_mask = split_calibration(tr) if a.calibration != "none" else tr["label"] < 0
    fit_mask = ~cal_mask
    if cal_mask.any() and (tr.loc[fit_mask, "label"].nunique() < 2 or tr.loc[cal_mask, "label"].nunique() < 2):
        cal_mask, fit_mask = tr["label"] < 0, tr["label"] >= 0
    calibrator = Calibrator("none", None)
    if cal_mask.any():
        base = build_model(a.seed, (len(tr.loc[fit_mask]) - max(int(tr.loc[fit_mask, "label"].sum()), 1))
                                        / max(int(tr.loc[fit_mask, "label"].sum()), 1))
        base.fit(tr.loc[fit_mask, FEATURES], tr.loc[fit_mask, "label"].values)
        calibrator = choose_calibrator(base, tr.loc[cal_mask], a.calibration)

    model = build_model(a.seed, weight)
    t = time.perf_counter()
    model.fit(tr[FEATURES], tr["label"].values)
    train_s = time.perf_counter() - t
    out_dir = os.path.dirname(a.out) or "."
    os.makedirs(out_dir, exist_ok=True)
    with open(a.out, "wb") as f:
        pickle.dump(model, f)
    cal_path = os.path.join(out_dir, "calibration.pkl")
    calibrator.save(cal_path)
    test_raw = evaluate(model, te[FEATURES], te["label"].values) if len(te) else None
    test_cal = evaluate(model, te[FEATURES], te["label"].values,
                        calibrator=calibrator) if len(te) else None
    holdout = {"scenario": a.holdout, "seed": "last seed",
               "runs": f"{a.test_frac:g} of runs, seed {a.seed}"}[a.split]
    test_runs = sorted(_group_key(te).unique())
    card = {"features": FEATURES, "dropped_features": drop, "split": a.split, "holdout": holdout,
            "train_runs": int(_group_key(tr).nunique()), "test_runs": len(test_runs),
            "test_runs_attack": int(te.groupby(_group_key(te))["label"].max().sum()) if len(te) else 0,
            "train_runs_attack": int(tr.groupby(_group_key(tr))["label"].max().sum()),
            "test_run_ids": test_runs,
            "train_rows": int(len(tr)), "train_positives": pos, "train_s": round(train_s, 2),
            "model_kb": round(os.path.getsize(a.out) / 1024, 1),
            "importance": dict(zip(FEATURES, map(int, model.feature_importances_))),
            "calibration": {"method": calibrator.method, "path": os.path.basename(cal_path),
                            "fit_rows": int(cal_mask.sum()),
                            "ece_before": test_raw["ece"] if test_raw else None,
                            "ece_after": test_cal["ece"] if test_cal else None,
                            "brier_before": test_raw["brier"] if test_raw else None,
                            "brier_after": test_cal["brier"] if test_cal else None},
            "test_local": test_raw, "test_local_calibrated": test_cal,
            "environment": environment()}
    if a.test_public:
        pub = pd.read_csv(a.test_public)
        X, y = pub[FEATURES], pub["label"].values
        card["test_public"] = {"file": os.path.basename(a.test_public), **evaluate(model, X, y)}
        card["test_public_calibrated"] = {"file": os.path.basename(a.test_public),
                                          **evaluate(model, X, y, calibrator=calibrator)}
    with open(os.path.join(out_dir, "model_card.json"), "w") as f:
        json.dump(card, f, indent=2)
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
