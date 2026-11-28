#!/usr/bin/env python3
"""Train the stage-2 LightGBM detector (owner: M2), variant B5-LGBM, study sections 9, 28.

    python ml/export_dataset.py                                  # our runs -> ml/data/local.csv
    python ml/train.py                                           # -> ml/model.pkl + ml/model_card.json
    python ml/train.py --test-public ml/data/insdn_features.csv  # + out-of-domain test

Split (no leakage, section 9): by default the model is trained on every scenario EXCEPT
--holdout (default S7, the pulsing attack it never saw) and tested on it; warm-up rows are
dropped. --split seed instead trains on seeds 1-2 and tests on seed 3.
Reported: precision, recall, FPR, PR-AUC, Brier score, ECE (calibration), inference time per
row, model size. The model is a pickled LGBMClassifier whose feature order is
config detector.features; sdn_mp/detector.py loads it when detector.type = lgbm.
"""
import argparse
import json
import os
import pickle
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from sdn_mp.config import load_config  # noqa: E402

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


def evaluate(model, X, y, threshold=0.5):
    import numpy as np
    from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix
    t = time.perf_counter()
    p = model.predict_proba(X)[:, 1]
    per_row_us = (time.perf_counter() - t) / max(len(X), 1) * 1e6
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="ml/data/local.csv")
    ap.add_argument("--split", choices=["scenario", "seed"], default="scenario")
    ap.add_argument("--holdout", default="S7", help="scenario kept for the test (split=scenario)")
    ap.add_argument("--test-public", default=None, help="converted InSDN / CIC CSV (ml/convert_public.py)")
    ap.add_argument("--out", default="ml/model.pkl")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    import lightgbm as lgb
    import pandas as pd

    df = pd.read_csv(a.data)
    df = df[df["warmup"] == 0]
    if a.split == "scenario":
        test_mask = df["scenario"] == a.holdout
        if not test_mask.any():
            sys.exit(f"no rows for holdout scenario {a.holdout}; use --holdout or --split seed")
    else:
        test_mask = df["seed"] == df["seed"].max()
    tr, te = df[~test_mask], df[test_mask]
    if tr["label"].nunique() < 2:
        sys.exit("the training part has only one class: add attack runs (S4, S5, S7) to results/")
    pos = max(int(tr["label"].sum()), 1)
    model = lgb.LGBMClassifier(n_estimators=200, num_leaves=15, learning_rate=0.05, min_child_samples=20,
                               scale_pos_weight=(len(tr) - pos) / pos, random_state=a.seed, verbose=-1)
    t = time.perf_counter()
    model.fit(tr[FEATURES].values, tr["label"].values)
    train_s = time.perf_counter() - t
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "wb") as f:
        pickle.dump(model, f)
    card = {"features": FEATURES, "split": a.split, "holdout": a.holdout if a.split == "scenario" else "last seed",
            "train_rows": int(len(tr)), "train_positives": pos, "train_s": round(train_s, 2),
            "model_kb": round(os.path.getsize(a.out) / 1024, 1),
            "importance": dict(zip(FEATURES, map(int, model.feature_importances_))),
            "test_local": evaluate(model, te[FEATURES].values, te["label"].values) if len(te) else None}
    if a.test_public:
        pub = pd.read_csv(a.test_public)
        card["test_public"] = {"file": os.path.basename(a.test_public),
                               **evaluate(model, pub[FEATURES].values, pub["label"].values)}
    with open(os.path.join(os.path.dirname(a.out) or ".", "model_card.json"), "w") as f:
        json.dump(card, f, indent=2)
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
