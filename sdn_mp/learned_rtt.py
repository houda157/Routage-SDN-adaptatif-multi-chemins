"""Learned RTT predictor for B6 feedback (experimental, behind feedback.predictor).

The analytic predictor (M/M/1 queue from counters) is biased at load onset. This
module replaces it by a model RTT ~ f(util, bps, hops, jitter, loss) trained on
nominal runs; feedback.py then thresholds the residual as before. Kept separate so
the analytic path stays the default and the fallback.
"""
import os


def load_model(path):
    import joblib
    if not os.path.isabs(path):
        from .config import REPO
        path = os.path.join(REPO, path)
    return joblib.load(path)


def feature_vector(utils, bps, hops, jitter, loss):
    """Feature order is fixed: it must match tools/train_learned_rtt.py."""
    import statistics
    us = [float(u) for u in utils] or [0.0]
    bs = [float(b) for b in bps] or [0.0]
    std = statistics.pstdev(us) if len(us) > 1 else 0.0
    return [max(us), sum(us) / len(us), std, sum(bs), max(bs),
            float(hops), float(jitter), float(loss or 0.0)]
