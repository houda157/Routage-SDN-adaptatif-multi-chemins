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
    flows = {"10.0.0.1>10.0.0.200/6/1/5201": {"src": "10.0.0.1", "path": A, "bps": 2e6}}   # traffic is on
    return {"t": t, "dt": 1.0, "sources": src, "links": links_state(), "flows": flows, "control": {}}


def test_detector_flags_attacker_not_legit():
    cfg = load_variant("B5")
    det = Detector(cfg)
    out = {}
    for t in range(70):          # warm-up: skip 0-10 s, learn 10-30 s; attack from 40 s
        out = det.update(_state(t, attack=t >= 40))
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


def test_detector_tolerates_legit_tcp_fluctuation():
    """A legit host whose rate swings +-40 % (normal for TCP under congestion) must not be flagged."""
    import random
    rnd = random.Random(0)
    det = Detector(load_variant("B5"))
    flagged = False
    for t in range(120):
        st = _state(t, attack=False)
        for s in st["sources"].values():
            f = rnd.uniform(0.6, 1.4)
            s["pkt_rate"] *= f
            s["byte_rate"] *= f
            s["pkt_per_flow"] *= f
        out = det.update(st)
        flagged |= any(v["suspect"] for v in out.values())
    assert not flagged


# ---------------- T2 (Abilene) ----------------
T2 = Topology("topos/t2.yaml")


def test_t2_topology_is_consistent():
    assert len(T2.switches) == 11 and len(T2.raw_links) == 14 and len(T2.links) == 28
    used = {}
    for l in T2.raw_links:
        for sw, port in ((l["a"], l["a_port"]), (l["b"], l["b_port"])):
            assert (sw, port) not in used, f"port {port} used twice on {sw}"
            used[(sw, port)] = True
    for name, h in T2.hosts.items():
        assert (h["switch"], h["port"]) not in used, f"{name} port collides on {h['switch']}"
        used[(h["switch"], h["port"])] = True
    g = T2.graph()
    for name, h in T2.hosts.items():
        if h["role"] in ("legit", "attacker"):
            dst = T2.hosts[h["dst"]]
            assert dst["role"] == "server"
            assert paths.k_paths(g, h["switch"], dst["switch"], 3), f"{name} has no path"


def test_t2_link_failure_keeps_everyone_connected():
    u, v = T2.traffic["S8"]["fail_link"]
    T2.set_link_up(u, v, False)
    try:
        g = T2.graph()
        for name, h in T2.hosts.items():
            if h["role"] == "legit":
                p = paths.shortest_by_delay(g, h["switch"], T2.hosts[h["dst"]]["switch"])
                assert f"{u}-{v}" not in T2.path_links(p)
    finally:
        T2.set_link_up(u, v, True)


def _t2_flows(scenario):
    flows = {}
    g = T2.graph()
    for f in T2.traffic[scenario]["flows"]:
        h = T2.hosts[f["host"]]
        p = paths.shortest_by_delay(g, h["switch"], T2.hosts[h["dst"]]["switch"])
        for i in range(f["n"]):
            flows[f"{f['host']}-{i}"] = {"src": h["ip"], "bps": f["rate_mbps"] * 1e6, "path": p}
    return flows


def _max_util(flows):
    load = {}
    for f in flows.values():
        for lid in T2.path_links(f["path"]):
            load[lid] = load.get(lid, 0.0) + f["bps"]
    return max(load[l] / (T2.links[l]["cap_mbps"] * 1e6) for l in load)


def test_t2_s2_overloads_shortest_paths_and_greedy_fixes_it():
    cfg = load_variant("B2", {"topology": {"file": "topos/t2.yaml"}})
    flows = _t2_flows("S2")
    assert _max_util(flows) > 1.0, "S2 on T2 must overload the B0 (shortest) paths"
    g = T2.graph()
    cands = {k: paths.k_paths(g, f["path"][0], f["path"][-1], 3) for k, f in flows.items()}
    ls = {lid: dict(l, bps=0.0, util=0.0, loss=0.0, q=1.0, age=0.1) for lid, l in T2.links.items()}
    assign = optimizer.greedy(flows, cands, ls, {}, cfg)
    moved = {k: dict(f, path=assign.get(k, f["path"])) for k, f in flows.items()}
    assert _max_util(moved) <= 1.0, "a feasible assignment exists; greedy must find one"


def test_scenarios_run_on_t1_and_t2():
    from scenarios import SCENARIOS

    class Fake:
        def __init__(self, topo):
            self.model, self.cfg = topo, load_variant("B5")
            self.calls = []
        def iperf(self, host, rate_mbps, **k): self.calls.append(("iperf", host, self.dst_of(host)))
        def ping(self, host, **k): self.calls.append(("ping", host))
        def attack(self, host, **k): self.calls.append(("attack", host, self.dst_of(host)))
        def at(self, t, label, fn): self.calls.append(("at", label))
        def dst_of(self, h): return self.model.hosts[h].get("dst", "srv")
        def hosts(self, role): return [n for n, h in self.model.hosts.items() if h["role"] == role]

    for topo, n_s2, fail in ((TOPO, 10, "link s2-s6 down"), (T2, 8, "link s7-s11 down")):
        for s in ("S1", "S2", "S4", "S8"):
            ctx = Fake(topo)
            SCENARIOS[s](ctx)
            assert any(c[0] == "iperf" for c in ctx.calls)
            if s == "S2":
                assert sum(c[0] == "iperf" for c in ctx.calls) == n_s2
            if s == "S4":
                assert [c[1] for c in ctx.calls if c[0] == "attack"] == ["a1", "a2"]
            if s == "S8":
                assert ("at", fail) in ctx.calls
    # T2 traffic goes to each host's own server
    ctx = Fake(T2)
    SCENARIOS["S2"](ctx)
    assert {c[2] for c in ctx.calls if c[0] == "iperf"} == {"srv1", "srv2", "srv3"}


def test_scores_logged_every_cycle_observe_only_in_b2():
    """info.scores holds one entry per source on every cycle, B0-B2 included (observe only):
    detector_acts is false there and nothing is pinned or mitigated."""
    for variant, acts in (("B2", False), ("B5", True)):
        pipe = Pipeline(TOPO, load_variant(variant))
        for t in range(5):
            st = {"t": 100.0 + t, "dt": 1.0, "links": links_state(0.1), "control": {},
                  "flows": {"10.0.0.1>10.0.0.200/6/1/5201": {"src": "10.0.0.1", "dst": "10.0.0.200",
                                                             "proto": 6, "path": A, "bps": 1e6}},
                  "sources": {ip: {"pkt_rate": 100.0, "byte_rate": 1e5, "new_flows_rate": 0.0,
                                   "pkt_per_flow": 50.0, "src_diversity": 2.0, "n_flows": 1}
                              for ip in ("10.0.0.1", "10.0.0.2")}}
            dec = pipe.step(st)
            assert set(dec["info"]["scores"]) == {"10.0.0.1", "10.0.0.2"}
            assert dec["info"]["detector_acts"] is acts
            if not acts:
                assert not dec["mitigation"] and not dec["info"]["link_risk"]
