"""The decision pipeline: ONE function per cycle, no Ryu inside (study section 30).

app.py calls it live; tools/replay.py calls it on a recorded log. Same code both ways.

    state  -> feedback -> detector -> risk -> costs -> candidates -> optimizer -> guard
           -> mitigation -> decision

Which steps run is set by cfg["features"] (the variant).
"""
import time

from . import cost, detector, feedback, guard, mitigation, optimizer, paths, risk


def r_hard_threshold(link_risk, c):
    """Risk above which a link is forbidden for legit classes. cost.r_hard_mode:
    absolute (default): cost.r_hard (0.8).
    percentile: the cost.r_hard_percentile-th percentile of the current link risks, never below
    cost.r_hard_floor (so a network with only low risks forbids nothing)."""
    if c.get("r_hard_mode", "absolute") != "percentile":
        return c["r_hard"]
    vals = sorted(link_risk.values())
    if not vals:
        return float("inf")
    q = min(max(c.get("r_hard_percentile", 90), 0), 100) / 100.0 * (len(vals) - 1)
    lo, hi = int(q), min(int(q) + 1, len(vals) - 1)
    pct = vals[lo] + (vals[hi] - vals[lo]) * (q - lo)
    return max(pct, c.get("r_hard_floor", 0.5))


class Pipeline:
    def __init__(self, topo, cfg):
        self.topo = topo
        self.cfg = cfg
        self.f = cfg["features"]
        self.detector = detector.Detector(cfg)
        self.mem = {}
        self.last_costs = {}
        self.last_risk = {}
        self.last_scores = {}
        # hosts declared as servers in the topology: never limited/blocked (mitigation guard)
        self.servers = {h["ip"] for h in topo.hosts.values() if h.get("role") == "server"}

    # ----- path for a NEW flow (called from Packet-In) -----
    def new_flow_path(self, key, src_sw, dst_sw, state=None):
        g = self.topo.graph(only_up=True)
        if src_sw == dst_sw:
            return [src_sw]
        mode = self.f["routing"]
        if mode == "static":
            return paths.shortest_by_delay(g, src_sw, dst_sw)
        if mode == "ecmp":
            return paths.ecmp_choice(g, src_sw, dst_sw, key)
        # dynamic (B1+): cheapest of K candidates under current costs
        if self._pinned(key.split(">")[0]):
            # suspect source: keep it on its nominal path, never spread it (study section 25)
            return paths.shortest_by_delay(g, src_sw, dst_sw)
        forbidden = self._forbidden()
        cands = paths.k_paths(g, src_sw, dst_sw, self.cfg["controller"]["k_paths"], forbidden) \
            or paths.k_paths(g, src_sw, dst_sw, self.cfg["controller"]["k_paths"])
        if not cands:
            return None
        if not self.last_costs:
            return cands[0]
        return min(cands, key=lambda p: cost.path_cost(self.topo.path_links(p), self.last_costs))

    def _pinned(self, src_ip):
        """B3+: flows of a SUSPECT source are not moved by the optimizer. Rerouting an
        attack only spreads it onto the healthy paths (study section 25); the legit flows
        move away from it instead, and mitigation (B5) deals with the source itself."""
        if not (self.f["risk_in_cost"] and self.cfg["security"]["pin_suspect_flows"]):
            return False
        return bool(self.last_scores.get(src_ip, {}).get("suspect"))

    def _forbidden(self):
        if not self.f["risk_in_cost"]:
            return ()
        rh = r_hard_threshold(self.last_risk, self.cfg["cost"])
        return tuple(l for l, r in self.last_risk.items() if r >= rh)

    def _may_recompute(self, t):
        """controller.max_decisions_per_s: at most that many optimizer recomputations per second.
        Cycles normally come every delta_s, but they bunch up after a stalled cycle (smoke S5 B5:
        a 17 s cycle, then back-to-back ones); broken-flow reroutes are never rate-limited."""
        rate = self.cfg["controller"].get("max_decisions_per_s") or 0
        last = self.mem.get("last_recompute_t")
        if rate > 0 and last is not None and t - last < 1.0 / rate - 1e-9:
            return False
        self.mem["last_recompute_t"] = t
        return True

    # ----- flows broken by a link failure: continuity, all variants -----
    def reroute_broken(self, state):
        changes = {}
        for key, fl in state["flows"].items():
            p = fl.get("path") or []
            links = self.topo.path_links(p)
            if any(not self.topo.links[l]["up"] for l in links):
                new = self.new_flow_path(key, p[0], p[-1], state)
                if new:
                    changes[key] = new
        return changes

    # ----- one control cycle -----
    def step(self, state):
        timings, info = {}, {}
        t0 = time.perf_counter()

        if self.f["feedback"]:
            state = feedback.apply(state, self.mem, self.cfg, scores=self.last_scores)
        quality = min((l["q"] for l in state["links"].values() if l["up"]), default=1.0)
        timings["feedback"] = time.perf_counter() - t0

        t1 = time.perf_counter()
        # the detector always runs so every cycle logs per-host scores in info.scores (B0-B2
        # included, observe only); only B3+ (risk_in_cost) and B5+ (mitigation) act on them
        detector_acts = bool(self.f["risk_in_cost"] or self.f["mitigation"])
        scores = self.detector.update(state, quality)
        link_risk = risk.link_exposure(state, scores) if self.f["risk_in_cost"] else {}
        self.last_risk = link_risk
        self.last_scores = scores
        timings["detect"] = time.perf_counter() - t1

        t2 = time.perf_counter()
        costs = cost.all_link_costs(state, self.cfg, link_risk)
        self.last_costs = costs
        timings["cost"] = time.perf_counter() - t2

        changes, opt_kind, repair = self.reroute_broken(state), None, None
        t3 = time.perf_counter()
        if self.f["reoptimize"] and state["flows"] and not self._may_recompute(state["t"]):
            opt_kind = "skipped(rate)"
        elif self.f["reoptimize"] and state["flows"]:
            g = self.topo.graph(only_up=True)
            k = self.cfg["controller"]["k_paths"]
            forbidden = self._forbidden()
            cands = {}
            for key, fl in state["flows"].items():
                p = fl.get("path") or []
                if len(p) < 2:
                    continue
                if self._pinned(fl.get("src")):
                    cands[key] = [p]       # only its current path: counted as load, never moved
                    continue
                cands[key] = paths.k_paths(g, p[0], p[-1], k, forbidden) or paths.k_paths(g, p[0], p[-1], k)
            optimizer.LAST_REPAIR.clear()
            proposed, opt_kind = optimizer.assign(state["flows"], cands, state["links"], link_risk, self.cfg)
            repair = dict(optimizer.LAST_REPAIR) or None
            moves = guard.filter_moves(proposed, state["flows"], costs, state["t"], self.mem, self.cfg)
            for key in moves:
                self.mem.setdefault("last_move", {})[key] = state["t"]
                self.mem.setdefault("prev_path", {})[key] = list(state["flows"][key].get("path") or [])
            changes.update({k_: v for k_, v in moves.items() if k_ not in changes})
        timings["optimize"] = time.perf_counter() - t3

        t4 = time.perf_counter()
        mit = mitigation.decide(scores, state["t"], self.mem, self.cfg, state, self.servers) \
            if self.f["mitigation"] else {}
        for ip, action in mit.items():
            if action in ("meter", "drop"):
                self.detector.reset_cusum(ip)
        timings["mitigation"] = time.perf_counter() - t4

        info.update(scores=scores, detector_acts=detector_acts, link_risk=link_risk, costs=costs, optimizer=opt_kind,
                    capacity_repair=repair,
                    control_risk=risk.control_risk(state, self.cfg), quality=quality,
                    mitigation_vetoes=list(self.mem.get("vetoes", [])) if self.f["mitigation"] else [],
                    feedback_degraded=list(self.mem.get("fb_degraded", [])) if self.f["feedback"] else [])
        return {"changes": changes, "mitigation": mit, "info": info, "timings": timings}
