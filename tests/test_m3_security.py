"""M3 tests: security scenarios, detector coverage, suspect-flow pinning."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp.config import load_variant     # noqa: E402
from sdn_mp.detector import Detector       # noqa: E402
from sdn_mp.pipeline import Pipeline       # noqa: E402
from sdn_mp.topo import Topology           # noqa: E402

T1 = Topology("topos/t1.yaml")
T2 = Topology("topos/t2.yaml")
A, B, C = ["s1", "s2", "s6"], ["s1", "s3", "s6"], ["s1", "s4", "s5", "s6"]
LEGIT = ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"]
ATT = "10.0.0.101"


class FakeCtx:
    def __init__(self, topo):
        self.model, self.cfg, self.calls = topo, load_variant("B5"), []

    def iperf(self, host, rate_mbps, **k): self.calls.append(("iperf", host))
    def ping(self, host, **k): self.calls.append(("ping", host))
    def attack(self, host, **k): self.calls.append(("attack", host, k))
    def at(self, t, label, fn): self.calls.append(("at", label))
    def dst_of(self, h): return self.model.hosts[h].get("dst", "srv")
    def hosts(self, role): return [n for n, h in self.model.hosts.items() if h["role"] == role]


def test_security_scenarios_registered_and_run_on_t1_t2():
    from scenarios import SCENARIOS
    for topo in (T1, T2):
        for s in ("S5", "S6", "S7"):
            ctx = FakeCtx(topo)
            SCENARIOS[s](ctx)
            attacks = [c for c in ctx.calls if c[0] == "attack"]
            assert attacks and any(c[0] == "iperf" for c in ctx.calls)
            if s == "S5":
                assert all(not c[2]["keep_port"] for c in attacks)            # new flow per packet
            if s == "S6":
                assert [c[1] for c in attacks] == [ctx.hosts("legit")[1]]     # no real attacker
            if s == "S7":
                assert len(attacks) == 5 * len(ctx.hosts("attacker"))


def _state(t, sources):
    flows = {"10.0.0.1>10.0.0.200/6/1/5201": {"src": "10.0.0.1", "path": ["s1", "s2", "s6"]}}  # traffic is on
    return {"t": t, "dt": 1.0, "links": {}, "flows": flows, "sources": sources, "control": {}, "feedback": {}}


def _src(pkt=230.0, nf=0.0, flows=3):
    return {"pkt_rate": pkt, "byte_rate": pkt * 1400, "n_flows": flows, "new_flows_rate": nf,
            "pkt_per_flow": pkt / flows}


def test_detector_flags_new_flow_storm_but_not_one_new_legit_flow():
    det = Detector(load_variant("B4"))
    for t in range(30):                                              # skip 10 s + learn 20 s
        det.update(_state(t, {ip: _src() for ip in LEGIT}))
    flagged = set()
    for t in range(30, 50):
        src = {ip: _src() for ip in LEGIT}
        src["10.0.0.2"] = _src(nf=1.0 if t == 35 else 0.0)        # one new legit flow
        src[ATT] = _src(pkt=300, nf=300, flows=300)                  # S5: 300 new flows/s
        flagged |= {ip for ip, s in det.update(_state(t, src)).items() if s["suspect"]}
    assert flagged == {ATT}



def test_server_and_shifted_legit_not_flagged_but_flood_is():
    """Smoke test 28/11: the pooled baseline flagged the server (it replies to every flow:
    ~4x the packets of a client) and CUSUM summed z~1.5 legit swings into CONFIRMED."""
    det = Detector(load_variant("B5"))
    srv = "10.0.0.200"
    for t in range(30):
        src = {ip: _src() for ip in LEGIT}
        src[srv] = _src(pkt=900, flows=12)
        det.update(_state(t, src))
    flagged = set()
    for t in range(30, 70):
        src = {ip: _src() for ip in LEGIT}
        src[srv] = _src(pkt=950, flows=12)
        src["10.0.0.3"] = _src(pkt=330)                              # legit TCP ramp, z ~ 1.5
        if t >= 50:
            src[ATT] = _src(pkt=3000, flows=1)                       # S4 flood
        flagged |= {ip for ip, s in det.update(_state(t, src)).items() if s["confirmed"]}
    assert flagged == {ATT}

def _pipe_state(paths_by_src):
    links = {l: dict(v, bps=0.0, util=0.0, loss=0.0, q=1.0, age=0.1) for l, v in T1.links.items()}
    flows = {}
    for i, (src, p, bps) in enumerate(paths_by_src):
        flows[f"{src}>10.0.0.200/17/{40000 + i}/80"] = {"src": src, "dst": "10.0.0.200", "path": p, "bps": bps}
    return {"t": 100.0, "dt": 1.0, "links": links, "flows": flows, "sources": {}, "control": {}, "feedback": {}}


def test_suspect_flows_are_pinned_from_b3():
    flows = [(ATT, A, 8e6)] + [(LEGIT[i % 4], A, 2.6e6) for i in range(6)]
    for variant, pinned in (("B3", True), ("B2", False)):
        cfg = load_variant(variant)
        pipe = Pipeline(T1, cfg)
        pipe.last_scores = {ATT: {"suspect": True, "score": 0.9}}
        pipe.detector.update = lambda state, q=1.0: {ATT: {"suspect": True, "score": 0.9, "raw": 1.0, "confirmed": True}}
        dec = pipe.step(_pipe_state(flows))
        moved_att = any(k.startswith(ATT) for k in dec["changes"])
        assert moved_att is (not pinned), variant
        if pinned:
            assert any(not k.startswith(ATT) for k in dec["changes"]), "legit flows must move away"
            assert pipe.new_flow_path(f"{ATT}>10.0.0.200/17/1/80", "s1", "s6") == A


def test_warmup_starts_at_first_flow_and_skips_the_tcp_ramp():
    """after-run S2 B6 seed3: the warm-up ran from controller start (~8 s before traffic) and
    learned the TCP ramp, so every legit client at its normal rate looked like an attacker."""
    cfg = load_variant("B5")
    det = Detector(cfg)
    idle = {"t": 0, "dt": 1.0, "links": {}, "flows": {}, "sources": {}, "control": {}, "feedback": {}}
    for t in range(-8, 0):                                           # controller up, no traffic yet
        assert det.update(dict(idle, t=t)) == {}
    assert det.t_start is None
    flagged = set()
    for t in range(0, 80):
        ramp = min(1.0, (t + 1) / 10.0)                              # legit TCP ramps up over 10 s
        out = det.update(_state(t, {ip: _src(pkt=230 * ramp) for ip in LEGIT}))
        if t < 30:
            assert all(s["score"] == 0.0 for s in out.values()), t   # no score before the baseline
        flagged |= {ip for ip, s in out.items() if s["suspect"]}
    assert det.t_start == 0 and det.base is not None
    assert flagged == set(), "legit hosts at their normal rate must not be flagged"
    assert min(det.warm["pkt_rate"]) == 230.0, "the ramp (first 10 s) must not be in the baseline"


def test_dropped_source_that_goes_silent_is_released():
    """after-run S4 B5: after the drop the attacker's rules expired, it vanished from the
    scores and decide() never looked at it again: no release was possible."""
    from sdn_mp import mitigation
    cfg = load_variant("B5")
    mem = {}
    hot = {ATT: {"score": 0.95, "confirmed": True, "suspect": True}}
    assert mitigation.decide(hot, 0, mem, cfg) == {ATT: "meter"}
    assert mitigation.decide(hot, 10, mem, cfg) == {ATT: "drop"}
    released_at = None
    for t in range(11, 60):
        if mitigation.decide({}, t, mem, cfg).get(ATT) == "release":   # silent: not scored at all
            released_at = t
            break
    assert released_at == 11 + cfg["mitigation"]["release_after_s"]
    assert ATT not in mem["mitigated"]
    assert cfg["mitigation"]["release_after_s"] == 15


def test_mitigation_resets_the_cusum_of_the_source():
    """after-run S3 B5: the CUSUM latch held raw at 0.8 for ~40 s while the metered source
    sent 2-6 pkt/s. When a source gets mitigated its CUSUM restarts from 0."""
    cfg = load_variant("B5")
    pipe = Pipeline(T1, cfg)
    pipe.detector.cusum[ATT] = 50.0
    pipe.detector.cusum["10.0.0.1"] = 7.0
    pipe.detector.update = lambda state, q=1.0: {
        ATT: {"suspect": True, "score": 0.95, "raw": 1.0, "confirmed": True},
        "10.0.0.1": {"suspect": False, "score": 0.1, "raw": 0.1, "confirmed": False}}
    dec = pipe.step(_pipe_state([(ATT, A, 8e6), ("10.0.0.1", B, 2e6)]))
    assert dec["mitigation"] == {ATT: "meter"}
    assert ATT not in pipe.detector.cusum
    assert pipe.detector.cusum["10.0.0.1"] == 7.0, "other sources keep their CUSUM"
