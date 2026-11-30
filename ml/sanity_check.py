#!/usr/bin/env python3
"""Sanity check of the stage-2 detector dataset (review point P18): is it trivially separable?

    python ml/sanity_check.py --data ml/data/local.csv --holdout S7

1. AUC of each feature ALONE (warm-up rows dropped), on the training part and on the holdout.
   AUC is max(auc, 1 - auc): a feature that separates "upside down" counts as separating.
   A single feature with AUC >= 0.99 means the task is trivial for that feature.
2. Retrain the same LightGBM (ml/train.py build_model) WITHOUT the 3 most separating features
   and report the holdout metrics, next to the full model's. If the model barely changes, it
   was not relying on one shortcut feature.
Prints JSON; nothing is written.
"""
import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from ml.train import FEATURES, build_model, evaluate  # noqa: E402


def single_auc(df, features):
    from sklearn.metrics import roc_auc_score
    out = {}
    for f in features:
        if df["label"].nunique() < 2:
            out[f] = None
            continue
        a = roc_auc_score(df["label"], df[f])
        out[f] = round(max(a, 1 - a), 4)
    return out


def fit_eval(tr, te, feats, seed):
    pos = max(int(tr["label"].sum()), 1)
    m = build_model(seed, (len(tr) - pos) / pos)
    m.fit(tr[feats], tr["label"].values)
    return evaluate(m, te[feats], te["label"].values)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="ml/data/local.csv")
    ap.add_argument("--holdout", default="S7")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--drop", type=int, default=3, help="how many top features to remove")
    a = ap.parse_args()

    import pandas as pd
    df = pd.read_csv(a.data)
    df = df[df["warmup"] == 0]
    te_mask = df["scenario"] == a.holdout
    tr, te = df[~te_mask], df[te_mask]
    auc_tr, auc_te = single_auc(tr, FEATURES), single_auc(te, FEATURES)
    ranked = sorted(FEATURES, key=lambda f: -(auc_tr[f] or 0))
    dropped = ranked[:a.drop]
    kept = [f for f in FEATURES if f not in dropped]
    out = {
        "rows_train": int(len(tr)), "positives_train": int(tr["label"].sum()),
        "rows_test": int(len(te)), "positives_test": int(te["label"].sum()),
        "single_feature_auc_train": auc_tr, "single_feature_auc_test": auc_te,
        "trivial_single_feature": [f for f in FEATURES if (auc_tr[f] or 0) >= 0.99 or (auc_te[f] or 0) >= 0.99],
        "full_model_test": fit_eval(tr, te, FEATURES, a.seed),
        "dropped": dropped, "kept": kept,
        "reduced_model_test": fit_eval(tr, te, kept, a.seed) if kept else None,
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
