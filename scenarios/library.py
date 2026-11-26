"""Scenario definitions. Friday: S1, S2, S4, S8. Saturday (TODO M4): S3, S5-S7, S9-S12."""
SERVER = "srv"
LEGIT = ["h1", "h2", "h3", "h4"]
ATTACKERS = ["a1", "a2"]


def s1_nominal(ctx):
    """4 TCP flows, 2 Mbit/s each = 8 Mbit/s < 10 (best path). Expect: no reroute."""
    for h in LEGIT:
        ctx.iperf(h, rate_mbps=2.0)
    ctx.ping("h1")


def s2_congestion(ctx):
    """10 TCP flows x 2.6 Mbit/s = 26 Mbit/s. Path A alone = 10, A+B (ECMP) = 22, A+B+C = 38.
    Expect: B0 saturates A, ECMP saturates A+B, B2 spreads over the 3 paths (H1)."""
    for i in range(10):
        ctx.iperf(LEGIT[i % 4], rate_mbps=2.6)
    ctx.ping("h1")


def s4_flood(ctx):
    """6 legit flows x 2 Mbit/s + 2 attackers UDP 1000 pkt/s x 1000 B (~8 Mbit/s each) from t0.
    -k keeps the source port fixed: this is a VOLUMETRIC attack, not a new-flow storm (S5).
    Expect: B2 moves legit traffic around, B5 limits a1/a2 at s1 (H2, H5)."""
    for i in range(6):
        ctx.iperf(LEGIT[i % 4], rate_mbps=2.0)
    ctx.ping("h1")
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    for a in ATTACKERS:
        ctx.attack(a, start=t0, pps=1000, size=1000, keep_port=True)


def s8_link_failure(ctx):
    """8 Mbit/s of legit TCP; link s2-s6 goes down at t0 + 20 s. Expect: every variant
    recovers; measure outage duration and goodput dip."""
    for h in LEGIT:
        ctx.iperf(h, rate_mbps=2.0)
    ctx.ping("h1")
    t_fail = ctx.cfg["experiment"]["event_t0_s"] + 20
    ctx.at(t_fail, "link s2-s6 down", lambda: ctx.net.configLinkStatus("s2", "s6", "down"))


def todo(name):
    def _f(ctx):
        raise NotImplementedError(f"scenario {name} not written yet (M4, Saturday)")
    return _f


SCENARIOS = {
    "S1": s1_nominal,
    "S2": s2_congestion,
    "S3": todo("S3 flash crowd"),
    "S4": s4_flood,
    "S5": todo("S5 low-rate new-flow attack (hping3 without -k, or scapy)"),
    "S6": todo("S6 injected false positive"),
    "S7": todo("S7 short alerts / flapping"),
    "S8": s8_link_failure,
    "S9": todo("S9 saturated network"),
    "S10": todo("S10 faulty feedback"),
    "S11": todo("S11 hidden QoS degradation (tc netem on a host)"),
    "S12": todo("S12 scale on fat-tree"),
}
