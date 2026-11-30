"""Control/optimizer limits: recomputation rate limit, LP capacity repair, r_hard modes, timing."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import optimizer                         # noqa: E402
from sdn_mp.config import load_config, load_variant  # noqa: E402
from sdn_mp.pipeline import Pipeline                    # noqa: E402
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
