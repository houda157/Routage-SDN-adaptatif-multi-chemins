"""Security scenarios (owner: M3), study table 34. Work on T1 and on T2.

S5  low-rate attack:     a new UDP flow per packet (random source port), few Mbit/s but
                         hundreds of Packet-In/s. Tests the control-plane features, not bps.
S6  injected false pos.: NO attack. One legit host suddenly sends a short, attack-like UDP
                         burst. Every alert is a false positive: measures the cost of a
                         wrong change (B4 vs B3).
S7  short alerts:        a pulsing attacker, 4 s on / 12 s off. Measures decay, flapping
                         and recovery time.
Legit background = the topology's S4 traffic (T2 'traffic' block) or 6 x 2 Mbit/s on T1.
Everything stays inside Mininet (lab only, study section 34).
"""
from .library import LEGIT


def _background(ctx):
    spec = ctx.model.traffic.get("S4")
    if spec:
        for f in spec["flows"]:
            for _ in range(int(f.get("n", 1))):
                ctx.iperf(f["host"], rate_mbps=float(f["rate_mbps"]))
        ctx.ping(spec.get("ping", spec["flows"][0]["host"]))
    else:
        for i in range(6):
            ctx.iperf(LEGIT[i % 4], rate_mbps=2.0)
        ctx.ping("h1")


def _legit(ctx):
    return ctx.hosts("legit")


def s5_low_rate(ctx):
    """Each attacker: 300 small UDP packets/s, a NEW source port each time (hping3 without -k)
    -> ~300 new flows/s and Packet-In/s per attacker, only ~0.3 Mbit/s.
    Expect: bps features see nothing, new_flows_rate + control risk flag them (feature coverage)."""
    _background(ctx)
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    for a in ctx.hosts("attacker"):
        ctx.attack(a, start=t0, pps=300, size=64, keep_port=False)


def s6_false_positive(ctx):
    """No attacker at all. At t0 the 2nd legit host sends a 6 s UDP burst (1000 pkt/s x 1000 B,
    like a backup job), then goes back to normal.
    Expect: the detector may flag it; B3 reroutes on it, B4 (memory + hysteresis) should move
    less and recover; B5 must not keep a legit host blocked (release after release_after_s)."""
    _background(ctx)
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    host = _legit(ctx)[1]
    ctx.attack(host, start=t0, pps=1000, size=1000, keep_port=True, duration=6, dport=9)
    ctx.at(t0, f"false positive burst {host}", lambda: None)


def s7_short_alerts(ctx):
    """Pulsing flood: 4 s ON / 12 s OFF from t0, 5 pulses, 1000 pkt/s x 1000 B per attacker.
    Expect: without memory (B3) routes flap at every pulse; with tau_down (B4+) the score
    decays slowly, fewer changes; measure time to recover after the last pulse."""
    _background(ctx)
    t0 = ctx.cfg["experiment"]["event_t0_s"]
    for k in range(5):
        for a in ctx.hosts("attacker"):
            ctx.attack(a, start=t0 + 16 * k, pps=1000, size=1000, keep_port=True, duration=4)


SCENARIOS = {"S5": s5_low_rate, "S6": s6_false_positive, "S7": s7_short_alerts}
