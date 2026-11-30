"""Public inference API for the stage-2 detector (owner: M2), study sections 9 and 28.

One entry point for the controller, the offline tools and the tests, so the feature order and
the probability calibration are applied the same way everywhere.

    from ml.inference import Predictor
    p = Predictor.load("ml/model.pkl", "ml/calibration.pkl")
    p.predict_score([{...}, {...}])     # list of feature dicts -> calibrated probability
    p.predict_score(X)                  # or a 2-D array in FEATURES order

The raw model stays a pickled LGBMClassifier (`ml/model.pkl`), so sdn_mp/detector.py keeps
loading it unchanged. The calibrator is a separate pickle (`ml/calibration.pkl`) written by
ml/train.py: it maps the raw score to a better-calibrated probability (isotonic or Platt).
Calibration does NOT change the ranking (PR-AUC); it changes the meaning of the threshold.
"""
import os
import pickle

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in os.sys.path:
    os.sys.path.insert(0, REPO)

from sdn_mp.config import load_config  # noqa: E402

FEATURES = load_config()["detector"]["features"]


def _clip(p):
    return np.clip(np.asarray(p, dtype=float), 1e-6, 1.0 - 1e-6)


def _logit(p):
    p = _clip(p)
    return np.log(p / (1.0 - p)).reshape(-1, 1)


class Calibrator:
    """Maps raw detector scores to calibrated probabilities.

    method = "isotonic" (monotone, non-parametric) or "platt" (logistic on the logit).
    `model is None` means identity (calibration disabled or not enough classes).
    """

    def __init__(self, method="none", model=None):
        self.method = method
        self.model = model

    def transform(self, p):
        p = _clip(p)
        if self.model is None:
            return p
        if self.method == "isotonic":
            return np.clip(self.model.predict(p), 0.0, 1.0)
        return self.model.predict_proba(_logit(p))[:, 1]

    @classmethod
    def fit(cls, p, y, method="isotonic"):
        p = _clip(p)
        y = np.asarray(y)
        if method in (None, "none") or len(np.unique(y)) < 2:
            return cls("none", None)
        if method == "isotonic":
            from sklearn.isotonic import IsotonicRegression
            ir = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
            ir.fit(p, y)
            return cls("isotonic", ir)
        if method == "platt":
            from sklearn.linear_model import LogisticRegression
            lr = LogisticRegression(C=1e6, solver="lbfgs")
            lr.fit(_logit(p), y)
            return cls("platt", lr)
        raise ValueError(f"unknown calibration method: {method}")

    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return pickle.load(f)


class Predictor:
    def __init__(self, model, calibrator=None):
        self.model = model
        self.calibrator = calibrator

    @classmethod
    def load(cls, model_path, calibration_path=None):
        with open(model_path, "rb") as f:
            model = pickle.load(f)
        cal = None
        if calibration_path and os.path.exists(calibration_path):
            cal = Calibrator.load(calibration_path)
        return cls(model, cal)

    def _columns(self):
        """Feature names the model was fitted with (train.py fits on a DataFrame), else None."""
        names = getattr(self.model, "feature_names_in_", None)
        return [str(c) for c in names] if names is not None else None

    def _matrix(self, rows):
        """Rows in FEATURES order, as a DataFrame with the training column names when the model
        has them: a bare array makes sklearn warn "X does not have valid feature names"."""
        if isinstance(rows, np.ndarray):
            X = rows
        else:
            rows = list(rows)
            if rows and isinstance(rows[0], dict):
                X = np.array([[float(r.get(f, 0.0)) for f in FEATURES] for r in rows], dtype=float)
            else:
                X = np.asarray(rows, dtype=float)
        X = np.atleast_2d(X)
        cols = self._columns()
        if cols is None:
            return X
        import pandas as pd
        return pd.DataFrame(X, columns=cols)

    def predict_raw(self, rows):
        return self.model.predict_proba(self._matrix(rows))[:, 1]

    def predict_score(self, rows):
        p = self.predict_raw(rows)
        return self.calibrator.transform(p) if self.calibrator is not None else p
