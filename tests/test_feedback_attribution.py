"""B6 feedback: queue-aware predicted RTT."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import feedback                  # noqa: E402
from sdn_mp.config import load_variant       # noqa: E402
from sdn_mp.topo import Topology             # noqa: E402

T1 = Topology("topos/t1.yaml")
SRV = "10.0.0.200"
A = ["s1", "s2", "s6"]
B = ["s1", "s3", "s6"]
FB = load_variant("B6")["feedback"]


def test_queue_delay_formula_clip_and_cap():
    tx = 1500 * 8 / 10e6 * 1000.0                        # 1.2 ms on a 10 Mbit/s link
    assert feedback.queue_delay_ms(10.0, 0.0, FB) == 0.0
    assert abs(feedback.queue_delay_ms(10.0, 0.5, FB) - tx) < 1e-9
    assert abs(feedback.queue_delay_ms(10.0, 0.8, FB) - 4 * tx) < 1e-9
    # u is clipped below 1 (no division by zero), and the delay never exceeds a full buffer
    full = FB["queue_buffer_pkts"] * tx
    assert feedback.queue_delay_ms(10.0, 1.5, FB) <= full
    assert feedback.queue_delay_ms(10.0, 0.999, dict(FB, queue_buffer_pkts=10)) == 10 * tx
    assert feedback.queue_delay_ms(0.0, 0.5, FB) == 0.0


def _links(util=None):
    util = util or {}
    return {l: dict(v, bps=0.0, util=util.get(l, 0.0), loss=0.0, q=1.0, age=0.1) for l, v in T1.links.items()}


def test_predicted_rtt_includes_queueing_of_both_directions():
    cfg = load_variant("B6")
    links = _links({"s1-s2": 0.8, "s6-s2": 0.5})
    st = {"t": 10.0, "dt": 1.0, "links": links, "sources": {}, "control": {},
          "flows": {f"10.0.0.1>{SRV}/1/0/0": {"src": "10.0.0.1", "dst": SRV, "proto": 1, "path": A}},
          "feedback": {f"10.0.0.1>{SRV}": {"t": 9.5, "agent": "h1", "src": "10.0.0.1", "dst": SRV,
                                           "rtt_p50_ms": 20.0, "rtt_p95_ms": 20.0, "loss": 0.0}}}
    feedback.apply(st, {}, cfg)
    r = st["feedback"][f"10.0.0.1>{SRV}"]
    tx = 1.2
    assert abs(r["queue_ms"] - (4 * tx + 1 * tx)) < 1e-6
    static = 2 * (2.5 + 2.5) + 4 * 0.5
    assert abs(r["predicted_ms"] - (static + r["queue_ms"])) < 1e-6


def _run(paths, rtt_of, seconds=60, util_of=None):
    """paths: ip -> switch path of its probe; one report every 5 s per agent."""
    cfg = load_variant("B6")
    mem, st = {}, None
    for t in range(seconds):
        w = float((t // 5) * 5)
        flows = {f"{ip}>{SRV}/1/0/0": {"src": ip, "dst": SRV, "proto": 1, "path": p} for ip, p in paths.items()}
        fbr = {f"{ip}>{SRV}": {"t": w, "agent": ip, "src": ip, "dst": SRV, "rtt_p50_ms": rtt_of(ip, w),
                               "rtt_p95_ms": rtt_of(ip, w), "loss": 0.0, "n": 10} for ip in paths}
        st = {"t": float(t), "dt": 1.0, "links": _links(util_of(t) if util_of else None), "flows": flows, "sources": {}, "control": {},
              "feedback": fbr}
        feedback.apply(st, mem, cfg)
    return st, mem


def test_queueing_the_counters_explain_is_not_blamed():
    # from t=30 path A runs at u = 0.6 (under counter_util_max) and the RTT grows by exactly the
    # M/M/1 queueing of its two forward links (2 x 1.5 x 1.2 ms): with the static prediction the
    # residual would jump by 3.6 ms (z = 3.6 > 3.5 with the 1 ms MAD floor); queue-aware, it does not
    paths = {"10.0.0.1": A, "10.0.0.2": A}
    util = {"s1-s2": 0.6, "s2-s6": 0.6}
    st, mem = _run(paths, lambda ip, w: 12.0 + (2 * 1.5 * 1.2 if w >= 30 else 0.0),
                   util_of=lambda t: util if t >= 26 else {})
    assert all(v == 0 for v in mem["fb_streak"].values()) and len(mem["fb_streak"]) == 2
    assert not mem["fb_u"]
    # control: the same RTT step WITHOUT the utilisation that explains it is flagged
    st, mem = _run(paths, lambda ip, w: 12.0 + (2 * 1.5 * 1.2 if w >= 30 else 0.0))
    assert all(v >= 1 for v in mem["fb_streak"].values())
