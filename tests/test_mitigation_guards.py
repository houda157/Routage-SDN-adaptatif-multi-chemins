"""Mitigation guards (flash crowd, after-run S3 B5): protect_services and two_way_veto.

S3: no attack, every client opens 4 extra TCP flows. B5 metered the 4 clients and dropped the
server (its reply traffic grew with the crowd): goodput 10.5 -> 4.1 Mbit/s. The guards veto the
ACTION only; the detector scores are unchanged. S4 (hping3 UDP flood) must still be limited.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import mitigation              # noqa: E402
from sdn_mp.config import load_variant     # noqa: E402
from sdn_mp.pipeline import Pipeline       # noqa: E402
from sdn_mp.telemetry import flow_key      # noqa: E402
from sdn_mp.topo import Topology           # noqa: E402

T1 = Topology("topos/t1.yaml")
SRV = "10.0.0.200"
LEGIT = ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"]
ATT = "10.0.0.101"
HOT = {"score": 0.95, "confirmed": True, "suspect": True}


def _flow(src, dst, proto, sport, dport, pps):
    return flow_key(src, dst, proto, sport, dport), {
        "src": src, "dst": dst, "proto": proto, "sport": sport, "dport": dport,
        "path": ["s1", "s2", "s6"], "pps": pps, "bps": pps * 8000.0}


def _state(t, tcp_clients=(), udp_flooders=(), new_flows=None):
    """TCP iperf client -> srv:5201+i with ACKs back (ratio 0.5); UDP hping3 flood -> srv:80,
    nothing back on its 5-tuple (only rate-limited ICMP errors, protocol 1)."""
    flows = {}
    for i, ip in enumerate(tcp_clients):
        for k in range(3):
            port = 40000 + 10 * i + k
            flows.update([_flow(ip, SRV, 6, port, 5201 + i, 200.0)])
            flows.update([_flow(SRV, ip, 6, 5201 + i, port, 100.0)])     # ACKs
    for ip in udp_flooders:
        flows.update([_flow(ip, SRV, 17, 40000, 80, 1000.0)])
        flows.update([_flow(SRV, ip, 1, 0, 0, 1.0)])                       # ICMP port unreachable
    sources = {}
    for f in flows.values():
        s = sources.setdefault(f["src"], {"pkt_rate": 0.0, "new_flows_rate": 0.0})
        s["pkt_rate"] += f["pps"]
    for ip, r in (new_flows or {}).items():
        sources.setdefault(ip, {"pkt_rate": 0.0, "new_flows_rate": 0.0})["new_flows_rate"] = r
    return {"t": t, "dt": 1.0, "links": {}, "flows": flows, "sources": sources,
            "control": {"packet_in_rate": 0.0, "flow_mod_rate": 0.0}, "feedback": {}}


def _servers():
    return {h["ip"] for h in T1.hosts.values() if h["role"] == "server"}


def test_guards_are_on_for_every_mitigation_variant():
    for v in ("B5", "B5-LGBM", "B6"):
        m = load_variant(v)["mitigation"]
        assert m["protect_services"] and m["two_way_veto"], v
        assert m["service_min_clients"] == 3 and m["two_way_min_ratio"] == 0.25, v


def test_declared_server_is_never_limited_or_blocked():
    cfg = load_variant("B5")
    cfg["mitigation"]["two_way_veto"] = False            # the service guard alone
    mem = {}
    for t in range(40):
        st = _state(t, tcp_clients=LEGIT[:1])            # one client only: not a "crowd"
        acts = mitigation.decide({SRV: HOT}, t, mem, cfg, st, _servers())
        assert SRV not in acts, t
    assert SRV not in mem["mitigated"]
    assert mem["vetoes"] == [{"ip": SRV, "reason": "service", "action": "meter"}]


def test_destination_of_many_clients_is_a_service_even_if_not_declared():
    cfg = load_variant("B5")
    cfg["mitigation"]["two_way_veto"] = False
    mem = {}
    st = _state(0, tcp_clients=LEGIT[:3])                # 3 distinct sources -> SRV
    assert mitigation.decide({SRV: HOT}, 0, mem, cfg, st, servers=()) == {}
    assert mem["vetoes"][0]["reason"] == "service"
    mem = {}
    st = _state(0, tcp_clients=LEGIT[:2])                # 2 sources only: not a service
    assert mitigation.decide({SRV: HOT}, 0, mem, cfg, st, servers=()) == {SRV: "meter"}


def test_flooders_do_not_make_their_target_a_service_and_two_way_client_is_not_limited():
    cfg = load_variant("B5")
    mem = {}
    acts = {}
    for t in range(10):
        st = _state(t, tcp_clients=LEGIT, udp_flooders=[ATT])
        acts = mitigation.decide({ip: HOT for ip in LEGIT + [SRV, ATT]}, t, mem, cfg, st, _servers())
        if t == 0:
            assert acts == {ATT: "meter"}
            reasons = {v["ip"]: v["reason"] for v in mem["vetoes"]}
            assert reasons[SRV] == "service"
            assert all(reasons[ip] == "two_way" for ip in LEGIT)
    for ip in LEGIT + [SRV]:
        assert ip not in mem["mitigated"]


def test_one_way_flooder_is_still_limited_then_blocked():
    """S4: hping3 --udp -k to srv:80. No reverse flow on its 5-tuple -> ratio 0."""
    cfg = load_variant("B5")
    mem = {}
    seen = {}
    for t in range(15):
        st = _state(t, tcp_clients=LEGIT, udp_flooders=[ATT])
        for ip, a in mitigation.decide({ATT: HOT}, t, mem, cfg, st, _servers()).items():
            seen[a] = t
    assert seen == {"meter": 0, "drop": cfg["mitigation"]["drop_after_s"]}
    assert all(v["ip"] != ATT for v in mem["vetoes"])


def test_low_rate_new_flow_attack_is_not_seen_as_two_way():
    """S5: one UDP packet per flow (new source port each time). Those packets go through
    Packet-In, not through flow counters (pps ~0), while the server's ICMP errors are counted:
    the new flows must count as forward packets, otherwise the ratio would be infinite."""
    cfg = load_variant("B5")
    mem = {}
    st = _state(0, tcp_clients=LEGIT)
    k, f = _flow(SRV, ATT, 1, 0, 0, 1.0)
    st["flows"][k] = f
    st["sources"][ATT] = {"pkt_rate": 0.0, "new_flows_rate": 300.0}
    assert mitigation.decide({ATT: HOT}, 0, mem, cfg, st, _servers()) == {ATT: "meter"}


def test_two_way_ratio_uses_a_window_not_one_cycle():
    """A reroute restarts one direction's counters (pps 0 for a cycle): a TCP client stays two-way."""
    cfg = load_variant("B5")
    mem = {}
    for t in range(4):
        mitigation.decide({}, t, mem, cfg, _state(t, tcp_clients=LEGIT[:1]), _servers())
    st = _state(4, tcp_clients=LEGIT[:1])
    for f in st["flows"].values():
        if f["src"] == SRV:
            f["pps"] = 0.0
    assert mitigation.decide({LEGIT[0]: HOT}, 4, mem, cfg, st, _servers()) == {}
    assert mem["vetoes"][0]["reason"] == "two_way"


def test_guards_off_keep_the_old_behaviour():
    cfg = load_variant("B5")
    cfg["mitigation"].update(protect_services=False, two_way_veto=False)
    mem = {}
    st = _state(0, tcp_clients=LEGIT)
    acts = mitigation.decide({ip: HOT for ip in LEGIT + [SRV]}, 0, mem, cfg, st, _servers())
    assert acts == {ip: "meter" for ip in LEGIT + [SRV]}


def test_pipeline_logs_the_vetoes_in_the_cycle_info():
    cfg = load_variant("B5")
    cfg["features"]["reoptimize"] = False                # no link counters in this fake state
    pipe = Pipeline(T1, cfg)
    assert pipe.servers == {SRV}
    pipe.detector.update = lambda state, q=1.0: {ip: dict(HOT, raw=1.0) for ip in LEGIT + [SRV, ATT]}
    st = _state(100.0, tcp_clients=LEGIT, udp_flooders=[ATT])
    dec = pipe.step(st)
    assert dec["mitigation"] == {ATT: "meter"}
    vetoed = {v["ip"]: v["reason"] for v in dec["info"]["mitigation_vetoes"]}
    assert vetoed == {SRV: "service", **{ip: "two_way" for ip in LEGIT}}
    assert dec["info"]["scores"][SRV]["confirmed"], "detection is unchanged, only the action is vetoed"
