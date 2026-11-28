"""Scenario definitions (owner: M4): S1, S2, S3, S4, S8, S9, S12.
S5-S7 are in security.py (M3), S10-S11 in endpoint.py (M2).

Each scenario works on any topology:
  - T1 (no 'traffic' block in its YAML): the defaults written below (h1..h4 -> srv).
  - T2+ : the topology YAML has traffic.<S>: {flows: [...], ping: h, fail_link: [u, v]}
    and every host sends to its own 'dst' server. Attackers = hosts with role attacker.
"""
LEGIT = ["h1", "h2", "h3", "h4"]          # T1 defaults
ATTACKERS = ["a1", "a2"]


def _spec(ctx, name):
    return ctx.model.traffic.get(name)


def _flows_from_spec(ctx, spec):
    for f in spec["flows"]:
        for _ in range(int(f.get("n", 1))):
            ctx.iperf(f["host"], rate_mbps=float(f["rate_mbps"]))
    ctx.ping(spec.get("ping", spec["flows"][0]["host"]))


def s1_nominal(ctx):
    """T1: 4 TCP flows, 2 Mbit/s each = 8 Mbit/s < 10 (best path). Expect: no reroute."""
    spec = _spec(ctx, "S1")
    if spec:
        return _flows_from_spec(ctx, spec)
    for h in LEGIT:
        ctx.iperf(h, rate_mbps=2.0)
    ctx.ping("h1")


def s2_congestion(ctx):
    """10 TCP flows x 2.6 Mbit/s = 26 Mbit/s. Path A alone = 10, A+B (ECMP) = 22, A+B+C = 38.
    Expect: B0 saturates A, ECMP saturates A+B, B2 spreads over the 3 paths (H1)."""
    spec = _spec(ctx, "S2")
    if spec:
        return _flows_from_spec(ctx, spec)
    for i in range(10):
        ctx.iperf(LEGIT[i % 4], rate_mbps=2.6)
    ctx.ping("h1")


def s4_flood(ctx):
    """6 legit flows x 2 Mbit/s + 2 attackers UDP 1000 pkt/s x 1000 B (~8 Mbit/s each) from t0.
    -k keeps the source port fixed: this is a VOLUMETRIC attack, not a new-flow storm (S5).
    Expect: B2 moves legit traffic around, B5 limits a1/a2 at their ingress switch (H2, H5)."""
    spec = _spec(ctx, "S4")
    if spec:
        _flows_from_spec(ctx, spec)
    else:
        for i in range(6):
            ctx.iperf(LEGIT[i % 4], rate_mbps=2.0)
        ctx.ping("h1")
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    for a in ctx.hosts("attacker"):
        ctx.attack(a, start=t0, pps=1000, size=1000, keep_port=True)


def s8_link_failure(ctx):
    """T1: 8 Mbit/s of legit TCP; link s2-s6 goes down at t0 + 20 s (T2: fail_link in YAML). Expect: every variant
    recovers; measure outage duration and goodput dip."""
    spec = _spec(ctx, "S8")
    if spec:
        _flows_from_spec(ctx, spec)
        u, v = spec["fail_link"]
    else:
        for h in LEGIT:
            ctx.iperf(h, rate_mbps=2.0)
        ctx.ping("h1")
        u, v = "s2", "s6"
    t_fail = ctx.cfg["experiment"]["event_t0_s"] + 20
    ctx.at(t_fail, f"link {u}-{v} down", lambda: ctx.net.configLinkStatus(u, v, "down"))


def _scaled(spec, factor):
    return dict(spec, flows=[dict(f, rate_mbps=float(f["rate_mbps"]) * factor) for f in spec["flows"]])


def s3_flash_crowd(ctx):
    """Legit surge: on top of the light S1 traffic, at t0 every legit host opens 4 NEW short TCP
    flows (1 Mbit/s, 15 s), spread over 5 s. Nothing malicious: every alert is a false positive.
    Expect: B2+ spread the extra load (H1); the detector should NOT flag the hosts (FPR, table 34)."""
    spec = _spec(ctx, "S1")
    if spec:
        _flows_from_spec(ctx, spec)
    else:
        for h in LEGIT:
            ctx.iperf(h, rate_mbps=2.0)
        ctx.ping("h1")
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    for i, h in enumerate(ctx.hosts("legit")):
        for j in range(4):
            ctx.iperf(h, rate_mbps=1.0, start=t0 + (i * 4 + j) * 5.0 / (4 * len(ctx.hosts("legit"))), duration=15)


def s9_saturated(ctx):
    """Demand above what ALL paths can carry: the S2 traffic with every rate x 2
    (T1: 20 flows x 2.6 = 52 Mbit/s > 38 Mbit/s over A+B+C). Nobody can serve it all.
    Expect: safe behaviour, no oscillation (reroutes stay bounded), unserved traffic visible."""
    spec = _spec(ctx, "S9") or (_scaled(_spec(ctx, "S2"), 2.0) if _spec(ctx, "S2") else None)
    if spec:
        return _flows_from_spec(ctx, spec)
    for i in range(20):
        ctx.iperf(LEGIT[i % 4], rate_mbps=2.6)
    ctx.ping("h1")


def s12_scale(ctx):
    """Scale (H6): run on T3 (fat-tree k=4, 20 switches) and T3k6 (45 switches) with the
    topology's S12 traffic; on T1/T2 it falls back to S2. Measure cycle p95, CPU, RSS, rules."""
    spec = _spec(ctx, "S12") or _spec(ctx, "S2")
    if spec:
        return _flows_from_spec(ctx, spec)
    return s2_congestion(ctx)


def todo(name):
    def _f(ctx):
        raise NotImplementedError(f"scenario {name} not written yet (M4, Saturday)")
    return _f


SCENARIOS = {
    "S1": s1_nominal,
    "S2": s2_congestion,
    "S3": s3_flash_crowd,
    "S4": s4_flood,
    "S5": todo("S5 low-rate new-flow attack (hping3 without -k, or scapy)"),
    "S6": todo("S6 injected false positive"),
    "S7": todo("S7 short alerts / flapping"),
    "S8": s8_link_failure,
    "S9": s9_saturated,
    "S10": todo("S10 faulty feedback"),
    "S11": todo("S11 hidden QoS degradation (tc netem on a host)"),
    "S12": s12_scale,
}
