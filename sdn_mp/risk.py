"""Link exposure to suspect traffic (owner: M3), study section 17.

r_e^traffic = sum_f b_f * a_src(f) / (sum_f b_f + eps)   over flows crossing link e.
This is EXPOSURE, not compromission of the switch.
r_control is global: Packet-In rate / threshold (low-rate attacks, S5).
"""
from .topo import link_id


def link_exposure(state, scores, eps=1.0):
    num, den = {}, {}
    for f in state["flows"].values():
        p = f.get("path") or []
        a = scores.get(f["src"], {}).get("score", 0.0)
        b = f.get("bps", 0.0)
        for i in range(len(p) - 1):
            lid = link_id(p[i], p[i + 1])
            num[lid] = num.get(lid, 0.0) + b * a
            den[lid] = den.get(lid, 0.0) + b
    return {lid: num[lid] / (den[lid] + eps) for lid in num}


def control_risk(state, cfg):
    thr = cfg["control_risk"]["packet_in_rate_thresh"]
    return min(1.0, state["control"].get("packet_in_rate", 0.0) / thr)
