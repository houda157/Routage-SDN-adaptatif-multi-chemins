"""Unit tests for the pure modules. Run anywhere (Windows, WSL, Linux):  python -m pytest -q
Every member adds tests for their module here before pushing."""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import cost, guard, mitigation, optimizer, paths  # noqa: E402
from sdn_mp.config import load_variant                         # noqa: E402
from sdn_mp.detector import Detector                           # noqa: E402
from sdn_mp.pipeline import Pipeline                           # noqa: E402
from sdn_mp.topo import Topology                               # noqa: E402

TOPO = Topology("topos/t1.yaml")
A, B, C = ["s1", "s2", "s6"], ["s1", "s3", "s6"], ["s1", "s4", "s5", "s6"]


def links_state(util=0.0):
    return {lid: dict(l, bps=util * l["cap_mbps"] * 1e6, util=util, loss=0.0, q=1.0, age=0.1)
            for lid, l in TOPO.links.items()}


def test_variants_load():
    for v in ["B0", "ECMP", "B1", "B2", "B3", "B4", "B5", "B6", "B2-LP", "B5-LGBM"]:
        assert load_variant(v)["controller"]["variant"] == v


def test_paths():
    g = TOPO.graph()
    assert paths.shortest_by_delay(g, "s1", "s6") == A
    assert paths.k_paths(g, "s1", "s6", 3) == [A, B, C]
    assert paths.ecmp_choice(g, "s1", "s6", "x") in (A, B)
    TOPO.set_link_up("s2", "s6", False)
    assert paths.shortest_by_delay(TOPO.graph(), "s1", "s6") == B
    TOPO.set_link_up("s2", "s6", True)


def test_phi_grows_near_saturation():
    c = load_variant("B2")["cost"]
    for kind in ("phi1", "phi2", "phi3"):
        cc = dict(c, phi=kind)
        assert cost.phi(0.95, cc) >= cost.phi(0.5, cc)


def test_greedy_spreads_load():
    cfg = load_variant("B2")
    flows = {f"f{i}": {"src": "10.0.0.1", "bps": 2.6e6, "path": A} for i in range(10)}
    cands = {k: [A, B, C] for k in flows}
    assign = optimizer.greedy(flows, cands, links_state(), {}, cfg)
    used = {tuple(p) for p in assign.values()}
    assert len(used) == 3, "26 Mbit/s cannot fit on one or two paths, greedy must use all 3"


def test_guard_hold_time():
    cfg = load_variant("B4")
    flows = {"f": {"bps": 5e6, "path": A}}
    costs = {l: 1.0 for l in TOPO.links}
    costs["s1-s2"] = costs["s2-s6"] = 10.0
    mem = {"last_move": {"f": 100.0}}
    assert guard.filter_moves({"f": B}, flows, costs, 105.0, mem, cfg) == {}       # held
    assert guard.filter_moves({"f": B}, flows, costs, 200.0, mem, cfg) == {"f": B}  # allowed


def _state(t, attack):
    src = {"10.0.0.1": {"byte_rate": 3e5, "pkt_rate": 220, "n_flows": 1, "new_flows_rate": 0, "pkt_per_flow": 220},
           "10.0.0.2": {"byte_rate": 3e5, "pkt_rate": 230, "n_flows": 1, "new_flows_rate": 0, "pkt_per_flow": 230}}
    if attack:
        src["10.0.0.101"] = {"byte_rate": 1e6, "pkt_rate": 1000, "n_flows": 1, "new_flows_rate": 0, "pkt_per_flow": 1000}
    return {"t": t, "dt": 1.0, "sources": src, "links": links_state(), "flows": {}, "control": {}}


def test_detector_flags_attacker_not_legit():
    cfg = load_variant("B5")
    det = Detector(cfg)
    out = {}
    for t in range(60):
        out = det.update(_state(t, attack=t >= 30))
    assert out["10.0.0.101"]["confirmed"]
    assert not out["10.0.0.1"]["suspect"]


def test_mitigation_meter_then_release():
    cfg = load_variant("B5")
    mem = {}
    hot = {"ip": {"score": 0.95, "confirmed": True, "suspect": True}}
    cold = {"ip": {"score": 0.0, "confirmed": False, "suspect": False}}
    assert mitigation.decide(hot, 0, mem, cfg) == {"ip": "meter"}
    assert mitigation.decide(hot, 20, mem, cfg) == {"ip": "drop"}
    mitigation.decide(cold, 30, mem, cfg)
    assert mitigation.decide(cold, 70, mem, cfg) == {"ip": "release"}


def test_pipeline_reroutes_on_link_failure():
    topo = copy.deepcopy(TOPO)
    pipe = Pipeline(topo, load_variant("B0"))
    topo.set_link_up("s2", "s6", False)
    st = {"flows": {"f": {"path": A}}}
    assert pipe.reroute_broken(st) == {"f": B}
