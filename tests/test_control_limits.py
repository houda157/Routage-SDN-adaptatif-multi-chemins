"""Control/optimizer limits: recomputation rate limit, LP capacity repair, r_hard modes, timing."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import optimizer                         # noqa: E402
from sdn_mp.config import load_config, load_variant  # noqa: E402
from sdn_mp.pipeline import Pipeline, r_hard_threshold  # noqa: E402
from sdn_mp.topo import Topology                     # noqa: E402

TOPO = Topology("topos/t1.yaml")
A, B, C = ["s1", "s2", "s6"], ["s1", "s3", "s6"], ["s1", "s4", "s5", "s6"]


def links_state(util=0.0):
    return {lid: dict(l, bps=util * l["cap_mbps"] * 1e6, util=util, loss=0.0, q=1.0, age=0.1)
            for lid, l in TOPO.links.items()}


def _state(t):
    flows = {f"10.0.0.{i}>10.0.0.200/6/{i}/5201": {"src": f"10.0.0.{i}", "dst": "10.0.0.200", "proto": 6,
                                                   "path": A, "bps": 3e6} for i in (1, 2, 3)}
    return {"t": t, "dt": 1.0, "links": links_state(0.5), "flows": flows, "sources": {}, "control": {}}


def test_max_decisions_per_s_limits_recomputations():
    cfg = load_variant("B2")
    assert cfg["controller"]["max_decisions_per_s"] == 2
    pipe = Pipeline(TOPO, cfg)
    kinds = [pipe.step(_state(t))["info"]["optimizer"] for t in (100.0, 100.2, 100.4, 100.5, 101.5)]
    assert kinds[0] == "greedy"
    assert kinds[1] == kinds[2] == "skipped(rate)"      # < 1/2 s after the last recomputation
    assert kinds[3] == kinds[4] == "greedy"


def test_rate_limit_off_and_broken_flows_still_rerouted():
    cfg = load_variant("B2", {"controller": {"max_decisions_per_s": 0}})
    pipe = Pipeline(TOPO, cfg)
    assert all(pipe.step(_state(100.0 + 0.1 * i))["info"]["optimizer"] == "greedy" for i in range(4))
    # a skipped recomputation never blocks the continuity reroute of a flow on a dead link
    pipe = Pipeline(TOPO, load_variant("B2"))
    pipe.step(_state(200.0))
    TOPO.set_link_up("s2", "s6", False)
    try:
        dec = pipe.step(_state(200.1))
        assert dec["info"]["optimizer"] == "skipped(rate)"
        assert len(dec["changes"]) == 3 and all(p != A for p in dec["changes"].values())
    finally:
        TOPO.set_link_up("s2", "s6", True)


def test_repair_moves_the_smallest_flow_to_its_next_candidate():
    links = links_state()
    demand = {"big": 6e6, "small": 4e6}                  # 10 Mbit/s on A (usable 8.5)
    assign = {"big": A, "small": A}
    cands = {"big": [A, B, C], "small": [A, B, C]}
    out, before, after = optimizer.repair_capacity(assign, cands, demand, links, rho=0.85)
    assert before == 2 and after == 0                    # s1-s2 and s2-s6 over, then none
    assert out == {"big": A, "small": B}


def test_repair_reports_violations_it_cannot_fix():
    links = links_state()
    demand = {"f": 20e6}                                 # no path carries 20 Mbit/s
    out, before, after = optimizer.repair_capacity({"f": A}, {"f": [A, B, C]}, demand, links, rho=0.85)
    assert before == 2 and after >= 1                    # stops once every candidate was tried


def test_lp_logs_violations_before_and_after_repair():
    pytest.importorskip("pulp")
    cfg = load_variant("B2-LP")
    flows = {f"f{i}": {"bps": 3.5e6, "path": A} for i in range(6)}       # 21 Mbit/s on 38 Mbit/s
    cands = {k: [A, B, C] for k in flows}
    out = optimizer.lp(flows, cands, links_state(), {}, cfg)
    assert set(optimizer.LAST_REPAIR) == {"violations_before", "violations_after"}
    assert optimizer.LAST_REPAIR["violations_after"] == 0
    assert not optimizer.violations(out, {k: 3.5e6 for k in flows}, links_state(), cfg["controller"]["rho"])


def test_r_hard_modes():
    c = load_config()["cost"]
    assert c["r_hard_mode"] == "absolute"                # default unchanged
    risks = {f"l{i}": r for i, r in enumerate([0.0, 0.1, 0.2, 0.3, 0.6, 0.7, 0.75, 0.78, 0.79, 0.95])}
    assert r_hard_threshold(risks, c) == 0.8
    pc = dict(c, r_hard_mode="percentile", r_hard_percentile=90, r_hard_floor=0.5)
    th = r_hard_threshold(risks, pc)
    assert 0.79 < th < 0.95                              # only the top 10 % of links is forbidden
    assert r_hard_threshold({"a": 0.1, "b": 0.2}, pc) == 0.5   # never below the floor
    assert r_hard_threshold({}, pc) == float("inf")


def test_experiment_timing():
    e = load_config()["experiment"]
    assert e["warmup_s"] == 10 and e["duration_s"] == 100
