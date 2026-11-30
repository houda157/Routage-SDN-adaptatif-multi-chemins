"""Anomaly detector (owner: M3) - variant B3.

Stage 1 (always): per-source z-scores against the warm-up baseline + CUSUM,
                  mapped to a raw score in [0, 1].
Stage 2 (optional, detector.type = lgbm): LightGBM model only for sources whose stage-1
                  score passes lgbm_trigger (study section 28, cascade).
Smoothing: EWMA with tau_up / tau_down. Asymmetric (memory) only when the guard is on (B4+);
                  in B3 tau_down = tau_up, i.e. no memory, so the ablation measures memory.
Gating: if data quality is below gating_q_min we OBSERVE ONLY: scores are frozen,
                  never decayed by missing data (section 19).
Output: {ip: {"raw", "score", "suspect", "confirmed"}}
"""
import math
import os
import pickle
import statistics

from .config import REPO


class Detector:
    def __init__(self, cfg):
        self.cfg = cfg
        self.d = cfg["detector"]
        self.cr = cfg["control_risk"]
        self.memory = cfg["features"]["guard"]
        self.t_start = None
        self.warm = {}            # feature -> list of values seen during warm-up (all sources)
        self.warm_ip = {}         # ip -> feature -> values: each warm-up source gets its OWN baseline
        self.base = None          # feature -> (median, scale), pooled: for sources unseen in warm-up
        self.base_ip = {}         # ip -> feature -> (median, scale)
        self.smooth = {}          # ip -> smoothed score
        self.cusum = {}           # ip -> S+
        self.streak = {}          # ip -> consecutive suspect windows
        self.model = self._load_model() if self.d["type"] == "lgbm" else None

    def _load_model(self):
        path = os.path.join(REPO, self.d["lgbm_model"])
        if os.path.exists(path):
            with open(path, "rb") as f:
                return pickle.load(f)
        return None   # TODO (M2/M3): model.pkl produced by ml/ notebook

    def _features(self, src):
        return {f: src[f] for f in self.d["features"] if f in src}

    def _baseline(self, warm):
        base = {}
        for k, vals in warm.items():
            med = statistics.median(vals) if vals else 0.0
            mad = statistics.median([abs(v - med) for v in vals]) if vals else 0.0
            floor = self.d.get("min_abs_spread", {}).get(k, 0.0)
            base[k] = (med, max(floor, 1.4826 * mad + 1e-6 + self.d["min_rel_spread"] * abs(med)))
        return base

    def reset_cusum(self, ip):
        """Called when a source gets mitigated: its CUSUM restarts from 0. Otherwise the latch
        (raw >= 0.8 while S > cusum_h) keeps the score high by itself long after the source
        was limited (after-run S3 B5: raw stuck at 0.8 for ~40 s at 2-6 pkt/s)."""
        self.cusum.pop(ip, None)

    def update(self, state, quality=1.0):
        t, dt = state["t"], state["dt"]
        feats = {ip: self._features(s) for ip, s in state["sources"].items()}
        zero = {ip: {"raw": 0.0, "score": 0.0, "suspect": False, "confirmed": False} for ip in feats}

        # ---- warm-up: learn what normal looks like ----
        # The clock starts at the first cycle that sees a flow, not at controller start
        # (~8 s before traffic), and the first zscore_warmup_skip_s are skipped: legit TCP
        # is still ramping up then, and a baseline learned on the ramp flagged every legit
        # host once it reached its normal rate (after-run S2 B6 seed3: all 4 clients metered).
        if self.base is None:
            if self.t_start is None:
                if not state.get("flows"):
                    return zero
                self.t_start = t
            elapsed = t - self.t_start
            skip = self.d.get("zscore_warmup_skip_s", 10.0)
            if elapsed < skip + self.d["zscore_warmup_s"]:
                if elapsed >= skip:
                    for ip, fv in feats.items():
                        for k, v in fv.items():
                            self.warm.setdefault(k, []).append(v)
                            self.warm_ip.setdefault(ip, {}).setdefault(k, []).append(v)
                return zero
            # Pooled baseline mixes the server (replies to every flow: many destinations, many
            # ACKs) with clients, so the server looked like an attacker in normal traffic.
            # A source seen during warm-up is compared with ITSELF; new sources with the pool.
            self.base = self._baseline(self.warm)
            self.base_ip = {ip: self._baseline(w) for ip, w in self.warm_ip.items()
                            if min(map(len, w.values()), default=0) >= self.d.get("min_warm_samples", 5)}

        out = {}
        for ip, fv in feats.items():
            base = self.base_ip.get(ip, self.base)
            zs = [(v - base[k][0]) / base[k][1] for k, v in fv.items() if k in base]
            zmax = max(zs) if zs else 0.0
            raw = max(0.0, min(1.0, zmax / self.d["z_alert"]))
            # CUSUM on the max z-score, step clipped at z_alert: one stats-counter catch-up
            # (z = 8 for a single cycle) must not latch S above h for many cycles by itself
            S = max(0.0, self.cusum.get(ip, 0.0) + min(zmax, self.d["z_alert"]) - self.d["cusum_nu"])
            self.cusum[ip] = S
            if S > self.d["cusum_h"]:
                raw = max(raw, 0.8)
            # control-plane signal (low-rate attack): many new flows from one source
            nf = state["sources"][ip].get("new_flows_rate", 0.0)
            raw = max(raw, min(1.0, nf / self.cr["new_flows_rate_thresh"]))
            # stage 2
            if self.model is not None and raw >= self.d["lgbm_trigger"]:
                try:
                    x = [[fv.get(k, 0.0) for k in self.d["features"]]]
                    names = getattr(self.model, "feature_names_in_", None)
                    if names is not None:     # fitted on a DataFrame (ml/train.py): same columns
                        import pandas as pd
                        x = pd.DataFrame(x, columns=list(self.d["features"]))[list(names)]
                    raw = float(self.model.predict_proba(x)[0][1])
                except Exception:
                    pass
            # smoothing + gating
            prev = self.smooth.get(ip, 0.0)
            if quality < self.d["gating_q_min"]:
                sm = prev                      # observe only
            else:
                tau = self.d["ewma_tau_up_s"] if (raw > prev or not self.memory) else self.d["ewma_tau_down_s"]
                g = 1.0 - math.exp(-dt / tau)
                sm = (1 - g) * prev + g * raw
            self.smooth[ip] = sm
            suspect = sm >= self.d["alert_threshold"] or (
                ip in self.streak and self.streak[ip] > 0 and sm > self.d["release_threshold"])
            self.streak[ip] = self.streak.get(ip, 0) + 1 if suspect else 0
            out[ip] = {"raw": raw, "score": sm, "suspect": suspect,
                       "confirmed": self.streak[ip] >= self.d["confirm_windows"]}
        return out
