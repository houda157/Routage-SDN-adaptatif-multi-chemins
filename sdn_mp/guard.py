"""Policy guard (owner: M5) - variant B4.

Keeps only the moves that are worth their cost (study sections 18, 24):
  - hold time: a flow that moved less than hold_time_s ago stays where it is
  - no return: a flow that moved less than min_return_s ago never goes back to the path it
    just left (after-run S1 B6: flows ping-ponged s1-s2-s6 <-> s1-s3-s6 right after the hold
    time, 27 returns to the previous path within 30 s in one 100 s run)
  - hysteresis: new path cost must be at least hysteresis_rel lower than the current one
  - switch cost: kappa1 * Mbit/s moved + kappa2 * rules changed must be paid by the gain
  - at most max_reroutes_per_cycle moves, best gains first
Without the guard (B2, B3) every proposed change is applied.
"""
from .cost import path_cost
from .topo import link_id


def _plinks(p):
    return [link_id(p[i], p[i + 1]) for i in range(len(p) - 1)]


def filter_moves(proposed, flows, costs, t, mem, cfg):
    """proposed: {key: new_path}; flows: STATE flows; costs: {link: c};
    mem['last_move']: {key: t}, mem['prev_path']: {key: path the flow left at its last move}"""
    changes = {k: p for k, p in proposed.items() if k in flows and flows[k].get("path") != p}
    if not cfg["features"]["guard"]:
        return changes
    g = cfg["guard"]
    last_move = mem.setdefault("last_move", {})
    prev_path = mem.get("prev_path", {})
    scored = []
    for key, new in changes.items():
        old = flows[key].get("path")
        if not old:
            scored.append((float("inf"), key, new))
            continue
        since = t - last_move.get(key, -1e9)
        if since < g["hold_time_s"]:
            continue
        if since < g.get("min_return_s", 30.0) and prev_path.get(key) == list(new):
            continue
        c_old, c_new = path_cost(_plinks(old), costs), path_cost(_plinks(new), costs)
        if c_new > (1.0 - g["hysteresis_rel"]) * c_old:
            continue
        mbps = flows[key].get("bps", 0.0) / 1e6
        rules = len(set(old) ^ set(new)) + 1
        gain = mbps * (c_old - c_new) - g["kappa1_per_mbit"] * mbps - g["kappa2_per_flowmod"] * rules
        if gain <= 0:
            continue
        scored.append((gain, key, new))
    scored.sort(reverse=True)
    return {key: new for _, key, new in scored[: g["max_reroutes_per_cycle"]]}
