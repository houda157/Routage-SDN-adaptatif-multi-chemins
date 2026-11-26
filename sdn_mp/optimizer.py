"""Global flow assignment (owner: M5).

greedy(): study section 15, "heuristique temps reel": biggest flows first, each on the
          candidate path with the lowest marginal cost given the load already placed,
          then local improving moves.
lp():     TODO (M5, Saturday): LP min-max utilisation with PuLP (section 16),
          same inputs/outputs as greedy() so the ablation is fair.

Inputs
  flows:      {key: flow dict from STATE (needs "bps", "path")}
  candidates: {key: [path, path, ...]}   paths = lists of switch names
  links:      STATE["links"]
  link_risk:  {link_id: r}  (zeros when risk is off)
  cfg
Output
  {key: path}
"""
from .cost import link_cost
from .topo import link_id

MIN_DEMAND_BPS = 1e5   # a flow is never assumed to need less than 0.1 Mbit/s


def _plinks(p):
    return [link_id(p[i], p[i + 1]) for i in range(len(p) - 1)]


def _marginal(path, b, load, links, link_risk, cfg):
    c, rho, w = cfg["cost"], cfg["controller"]["rho"], cfg["optimizer"]["unserved_penalty_w"]
    total = 0.0
    for lid in _plinks(path):
        l = links[lid]
        cap = l["cap_mbps"] * 1e6
        new_load = load.get(lid, 0.0) + b
        total += link_cost(l, c, link_risk.get(lid, 0.0), util_override=min(new_load / cap, 0.999))
        excess = new_load - rho * cap
        if excess > 0:
            total += w * excess / cap
    return total


def objective(assign, flows, links, link_risk, cfg):
    load = {}
    for key, p in assign.items():
        b = max(flows[key].get("bps", 0.0), MIN_DEMAND_BPS)
        for lid in _plinks(p):
            load[lid] = load.get(lid, 0.0) + b
    J = 0.0
    for key, p in assign.items():
        b = max(flows[key].get("bps", 0.0), MIN_DEMAND_BPS)
        J += b / 1e6 * _marginal(p, 0.0, load, links, link_risk, cfg)
    return J


def greedy(flows, candidates, links, link_risk, cfg):
    load, assign = {}, {}
    order = sorted(flows, key=lambda k: -flows[k].get("bps", 0.0))
    for key in order:
        cands = candidates.get(key) or []
        if not cands:
            continue
        b = max(flows[key].get("bps", 0.0), MIN_DEMAND_BPS)
        best = min(cands, key=lambda p: _marginal(p, b, load, links, link_risk, cfg))
        assign[key] = best
        for lid in _plinks(best):
            load[lid] = load.get(lid, 0.0) + b

    # local improvement: try moving one flow at a time
    J = objective(assign, flows, links, link_risk, cfg)
    for _ in range(cfg["optimizer"]["greedy_max_swaps"]):
        improved = False
        for key in order:
            for p in candidates.get(key, []):
                if key not in assign or p == assign[key]:
                    continue
                trial = dict(assign)
                trial[key] = p
                Jt = objective(trial, flows, links, link_risk, cfg)
                if Jt < J - 1e-9:
                    assign, J, improved = trial, Jt, True
                    break
            if improved:
                break
        if not improved:
            break
    return assign


def lp(flows, candidates, links, link_risk, cfg):
    """TODO (M5): min z s.t. L_e(x) <= z*C_e, sum_p x_fp = 1 (PuLP + CBC), then round
    to one path per flow and check capacities. Must return {key: path} like greedy()."""
    raise NotImplementedError("LP optimizer not implemented yet (M5)")


def assign(flows, candidates, links, link_risk, cfg):
    if cfg["optimizer"]["type"] == "lp":
        try:
            return lp(flows, candidates, links, link_risk, cfg), "lp"
        except NotImplementedError:
            return greedy(flows, candidates, links, link_risk, cfg), "greedy(fallback)"
    return greedy(flows, candidates, links, link_risk, cfg), "greedy"
