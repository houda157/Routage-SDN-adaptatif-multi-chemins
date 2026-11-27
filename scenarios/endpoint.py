"""End-to-end feedback scenarios (owner: M2), study table 34. Work on T1 and T2.

S10 faulty feedback: no network problem at all. From t0 the first legit host's agent LIES
    (RTT x 10, 20 % loss) for 40 s and the second one goes SILENT. Expect: no mitigation of
    anybody, the lying agent is outvoted by the healthy ones on the same links, the silent one
    is ignored after agent_timeout_s (criterion: "absence de mitigation erronee").
S11 hidden QoS degradation: from t0, +30 ms one-way delay on one link of the busiest path
    (tc netem, both directions). Port counters do not see delay, only the agents do.
    Expect: B6 moves the flows away from that path, B5 does not (H4).
Legit background = the topology's S1 traffic (T2 'traffic' block) or 4 x 2 Mbit/s on T1.
"""
from .library import LEGIT

T1_DEGRADED_LINK = ("s2", "s6")         # path A, used by everyone in B0..B5 at low load
T2_DEGRADED_LINK = ("s7", "s11")        # CHI-NYC, on the west->east route


def _background(ctx):
    spec = ctx.model.traffic.get("S1")
    if spec:
        for f in spec["flows"]:
            for _ in range(int(f.get("n", 1))):
                ctx.iperf(f["host"], rate_mbps=float(f["rate_mbps"]))
        ctx.ping(spec.get("ping", spec["flows"][0]["host"]))
    else:
        for h in LEGIT:
            ctx.iperf(h, rate_mbps=2.0)
        ctx.ping("h1")


def s10_faulty_feedback(ctx):
    _background(ctx)
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    legit = ctx.hosts("legit")
    ctx.agent(legit[0], mode="lie", fault_start=t0, fault_duration=40)
    ctx.agent(legit[1], mode="silent", fault_start=t0)


def degrade_link(ctx, u, v, extra_ms):
    """Add extra one-way delay on both interfaces of link u-v, keeping its bandwidth."""
    for l in ctx.model.raw_links:
        if {l["a"], l["b"]} == {u, v}:
            break
    else:
        raise ValueError(f"no link {u}-{v}")
    delay = f"{l['delay_ms'] + extra_ms}ms"
    for sw, port in ((l["a"], l["a_port"]), (l["b"], l["b_port"])):
        intf = ctx.net.get(sw).intf(f"{sw}-eth{port}")
        intf.config(bw=l["bw_mbps"], delay=delay, max_queue_size=100)


def s11_hidden_degradation(ctx):
    _background(ctx)
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    u, v = T2_DEGRADED_LINK if ctx.model.traffic else T1_DEGRADED_LINK
    spec = ctx.model.traffic.get("S11") or {}
    u, v = spec.get("degrade_link", (u, v))
    extra = float(spec.get("extra_delay_ms", 30))
    ctx.at(t0, f"netem +{extra:.0f}ms on {u}-{v}", lambda: degrade_link(ctx, u, v, extra))


SCENARIOS = {"S10": s10_faulty_feedback, "S11": s11_hidden_degradation}
