"""M1 tests: demand estimate, and the controller's OpenFlow messages (needs OS-Ken: skipped
on Windows machines without it)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import demand                   # noqa: E402
from sdn_mp.config import load_variant      # noqa: E402
from sdn_mp.topo import Topology            # noqa: E402

T1 = Topology("topos/t1.yaml")
A, B = ["s1", "s2", "s6"], ["s1", "s3", "s6"]


def _state(t, util_a, bps, last_move=None, age=100.0):
    links = {l: dict(v, util=util_a if l in ("s1-s2", "s2-s6") else 0.1) for l, v in T1.links.items()}
    return {"t": t, "dt": 1.0, "links": links,
            "flows": {"f": {"path": A, "bps": bps, "last_move": last_move, "age": age}}}


def test_squeezed_flow_keeps_its_peak_demand():
    cfg, mem = load_variant("B4"), {}
    demand.estimate(_state(0, 0.5, 3e6), mem, cfg)              # free: 3 Mbit/s
    st = demand.estimate(_state(1, 0.98, 1e6), mem, cfg)        # squeezed: measures 1
    assert st["flows"]["f"]["bps"] > 2.5e6 and st["flows"]["f"]["bps_measured"] == 1e6
    st = demand.estimate(_state(2, 0.5, 1e6), mem, cfg)         # not squeezed: it really slowed down
    assert st["flows"]["f"]["bps"] == 1e6


def test_counters_restart_after_reroute_does_not_look_like_zero_demand():
    cfg, mem = load_variant("B4"), {}
    demand.estimate(_state(0, 0.5, 3e6), mem, cfg)
    st = demand.estimate(_state(1, 0.5, 0.0, last_move=0.5), mem, cfg)
    assert st["flows"]["f"]["bps"] > 2.5e6
    assert demand.estimate(_state(10, 0.5, 0.0, last_move=0.5), mem, cfg)["flows"]["f"]["bps"] == 0.0


# ---------------- OpenFlow messages, with fake switches ----------------
osken = pytest.importorskip("os_ken")


class FakeDP:
    def __init__(self, dpid):
        from os_ken.ofproto import ofproto_v1_3 as ofp, ofproto_v1_3_parser as parser
        self.id, self.ofproto, self.ofproto_parser = dpid, ofp, parser
        self.sent, self.xid = [], 0

    def set_xid(self, msg):
        self.xid += 1
        msg.set_xid(self.xid)
        return self.xid

    def send_msg(self, msg):
        if msg.xid is None:
            self.set_xid(msg)
        msg.serialize()                    # raises if a field is wrong
        self.sent.append(msg)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SDN_VARIANT", "B4")
    monkeypatch.setenv("SDN_LOG", str(tmp_path / "c.jsonl"))
    from sdn_mp import app as appmod
    monkeypatch.setattr(appmod.hub, "spawn", lambda *a, **k: None)
    a = appmod.SdnMultipath()
    for sw, s in T1.switches.items():
        a.dps[sw] = FakeDP(s["dpid"])
    return a


def test_install_sends_rules_then_barriers_and_logs_latency(app):
    from os_ken.ofproto import ofproto_v1_3_parser as p
    key = "10.0.0.1>10.0.0.200/6/40000/5201"
    fields = dict(eth_type=0x0800, ipv4_src="10.0.0.1", ipv4_dst="10.0.0.200", ip_proto=6,
                  tcp_src=40000, tcp_dst=5201)
    app.flows[key] = {"src": "10.0.0.1", "dst": "10.0.0.200", "proto": 6, "sport": 40000, "dport": 5201,
                      "path": A, "since": 0, "last_move": None, "cookie": app._cookie(key), "fields": fields,
                      "dst_host": T1.hosts["srv"]}
    app._install(key, A)
    app._reroute(key, B, "optimizer")
    kinds = [type(m).__name__ for sw in ("s1", "s2", "s3", "s6") for m in app.dps[sw].sent]
    assert "OFPFlowMod" in kinds and "OFPBarrierRequest" in kinds
    assert app._rule_count() == 3 + 5 * 6
    # answer every barrier: both installs confirmed
    for (dpid, xid) in list(app.barriers):
        msg = p.OFPBarrierReply(app.dps[T1.dpid_to_sw[dpid]])
        msg.xid = xid
        app.barrier_reply(type("Ev", (), {"msg": msg})())
    assert not app.barriers
    log = open(os.environ["SDN_LOG"]).read()
    assert log.count('"type": "install"') == 2


def test_one_full_cycle_runs_and_logs_rule_count(app):
    app._cycle()
    import json
    recs = [json.loads(l) for l in open(os.environ["SDN_LOG"])]
    cyc = [r for r in recs if r["type"] == "cycle"]
    assert cyc and cyc[-1]["n_rules"] == 30 and "install_ms" in cyc[-1]
    assert not [r for r in recs if r["type"] == "error"]
