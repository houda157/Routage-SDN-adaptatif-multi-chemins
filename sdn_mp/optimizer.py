"""Global flow assignment (owner: M5).

greedy(): study section 15, "heuristique temps reel": biggest flows first, each on the
          candidate path with the lowest marginal cost given the load already placed,
          then local improving moves.
lp():     study sections 12 and 16: fractional path LP (PuLP + CBC), min-max utilisation
          relative to rho*C_e plus a small path-cost term, then rounded to ONE path per
          flow (indivisible version, what OpenFlow per-flow rules can install) and repaired
          (repair_capacity): while a link carries more than rho*C_e, the smallest flow on it
          moves to its next candidate path. Same inputs/outputs and same cost function as
          greedy(), so the ablation greedy vs LP is fair.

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


_LP = {"cycle": 0, "last": {}}     # LP runs every lp_every_n_cycles; in between, keep its plan
LAST_REPAIR = {}                   # capacity violations before / after the last LP repair (logged)


def link_loads(assign, demand):
    load = {}
    for k, p in assign.items():
        for l in _plinks(p):
            load[l] = load.get(l, 0.0) + demand[k]
    return load


def violations(assign, demand, links, rho):
    """Links whose assigned load exceeds the usable capacity rho*C_e."""
    load = link_loads(assign, demand)
    return {l: v for l, v in load.items() if l in links and v > rho * links[l]["cap_mbps"] * 1e6 + 1e-6}


def repair_capacity(assign, candidates, demand, links, rho, max_moves=None):
    """After rounding: while a link is over rho*C_e, move the SMALLEST flow on it that still has
    an untried candidate to its next candidate path (candidate order = K-shortest order).
    Each flow tries each candidate at most once, so the loop ends. Returns (assign, before, after)
    with the number of violated links before and after the repair."""
    out = dict(assign)
    before = len(violations(out, demand, links, rho))
    tried = {k: {tuple(p)} for k, p in out.items()}
    max_moves = max_moves if max_moves is not None else sum(len(c) for c in candidates.values())
    for _ in range(max_moves):
        viol = violations(out, demand, links, rho)
        if not viol:
            break
        moved = False
        for l in sorted(viol, key=lambda e: -(viol[e] / (links[e]["cap_mbps"] * 1e6))):
            on = sorted((k for k, p in out.items() if l in _plinks(p)), key=lambda k: (demand[k], k))
            for k in on:
                nxt = [p for p in candidates.get(k, []) if tuple(p) not in tried[k]]
                if not nxt:
                    continue
                cur = candidates[k].index(out[k]) if out[k] in candidates[k] else -1
                after_cur = [p for p in nxt if candidates[k].index(p) > cur]
                new = (after_cur or nxt)[0]
                tried[k].add(tuple(new))
                out[k] = new
                moved = True
                break
            if moved:
                break
        if not moved:
            break
    return out, before, len(violations(out, demand, links, rho))


def _path_cost_now(path, links, link_risk, cfg):
    c = cfg["cost"]
    return sum(link_cost(links[l], c, link_risk.get(l, 0.0)) for l in _plinks(path))


def lp(flows, candidates, links, link_risk, cfg):
    """min  z + mu * sum_f sum_p (b_f/B) c_p x_fp
       s.t. sum_p x_fp = 1                     (every flow placed)
            sum_f sum_p a_ep b_f x_fp <= z * rho * C_e     for every used link e
            0 <= x_fp <= 1,  z >= 0
    z > 1 means the demand does not fit under the margin rho: the LP still returns the
    least-bad plan (no "infeasible" crash, study section 12). Returns {key: path}."""
    import pulp

    o = cfg["optimizer"]
    rho, mu = cfg["controller"]["rho"], o.get("lp_cost_weight", 0.01)
    keys = [k for k in flows if candidates.get(k)]
    if not keys:
        return {}
    b = {k: max(flows[k].get("bps", 0.0), MIN_DEMAND_BPS) for k in keys}
    B = sum(b.values())
    prob = pulp.LpProblem("minmax_util", pulp.LpMinimize)
    z = pulp.LpVariable("z", lowBound=0)
    x, on_link, pcost = {}, {}, {}
    for i, k in enumerate(keys):
        for j, p in enumerate(candidates[k]):
            v = pulp.LpVariable(f"x_{i}_{j}", lowBound=0, upBound=1)
            x[k, j] = v
            pcost[k, j] = _path_cost_now(p, links, link_risk, cfg)
            for lid in _plinks(p):
                on_link.setdefault(lid, []).append((b[k], v))
    prob += z + mu * pulp.lpSum(b[k] / B * pcost[k, j] * v for (k, j), v in x.items())
    for k in keys:
        prob += pulp.lpSum(x[k, j] for j in range(len(candidates[k]))) == 1
    for lid, terms in on_link.items():
        cap = rho * links[lid]["cap_mbps"] * 1e6
        prob += pulp.lpSum(bk * v for bk, v in terms) <= z * cap
    status = prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=o["lp_time_limit_s"]))
    if pulp.LpStatus[status] not in ("Optimal", "Not Solved") or z.value() is None:
        raise RuntimeError(f"LP status {pulp.LpStatus[status]}")

    # rounding: biggest flows first, take the path with the largest x that still fits
    # under rho*C_e given what is already placed; if none fits, the largest x.
    load, out = {}, {}
    for k in sorted(keys, key=lambda k: -b[k]):
        order = sorted(range(len(candidates[k])), key=lambda j: -(x[k, j].value() or 0.0))
        pick = order[0]
        for j in order:
            if (x[k, j].value() or 0.0) <= 1e-6:
                break
            if all(load.get(l, 0.0) + b[k] <= rho * links[l]["cap_mbps"] * 1e6
                   for l in _plinks(candidates[k][j])):
                pick = j
                break
        out[k] = candidates[k][pick]
        for l in _plinks(out[k]):
            load[l] = load.get(l, 0.0) + b[k]
    out, before, after = repair_capacity(out, {k: candidates[k] for k in keys}, b, links, rho)
    LAST_REPAIR.clear()
    LAST_REPAIR.update(violations_before=before, violations_after=after)
    return out


def lp_cached(flows, candidates, links, link_risk, cfg):
    """LP every lp_every_n_cycles cycles; in between, reuse its plan for known flows and
    place new flows with greedy (the LP is the slow, careful planner)."""
    n = cfg["optimizer"]["lp_every_n_cycles"]
    run_now = _LP["cycle"] % n == 0 or any(k not in _LP["last"] for k in flows)
    _LP["cycle"] += 1
    if run_now:
        _LP["last"] = lp(flows, candidates, links, link_risk, cfg)
        return dict(_LP["last"]), "lp"
    plan = {k: p for k, p in _LP["last"].items() if k in flows and p in candidates.get(k, [])}
    return plan, "lp(cached)"


def assign(flows, candidates, links, link_risk, cfg):
    if cfg["optimizer"]["type"] == "lp":
        try:
            return lp_cached(flows, candidates, links, link_risk, cfg)
        except Exception:                      # solver missing / timeout: never stall a cycle
            return greedy(flows, candidates, links, link_risk, cfg), "greedy(fallback)"
    return greedy(flows, candidates, links, link_risk, cfg), "greedy"
