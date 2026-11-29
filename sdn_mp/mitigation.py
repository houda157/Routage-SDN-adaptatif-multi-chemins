"""Targeted mitigation (owner: M3) - variant B5, study section 25.

Only CONFIRMED high-confidence sources are acted on, at the ingress switch:
  meter (rate limit) first -> drop if still suspect after drop_after_s
  -> release when the score stays under release_threshold for release_after_s.
A mitigated source that is no longer scored at all (silent: after a drop its flow rules
expire, telemetry forgets it, the detector stops scoring it) counts as calm (score 0);
otherwise it could never be released (after-run S4 B5: drop at 57.9 s, never released).

Two guards veto the ACTION (meter, or meter -> drop); the detector score is unchanged.
After-run S3 B5 (flash crowd, no attack): the 4 clients were metered and the server, whose
ACK/reply traffic grew with the crowd, was dropped: goodput 10.5 -> 4.1 Mbit/s.
  protect_services: never act on a service host: a host with role "server" in the topology,
                    or an IP that is the destination of flows from >= service_min_clients
                    distinct sources in the current state (sources mitigated for one-way
                    traffic, i.e. real attackers, are not counted as clients).
  two_way_veto:     never act on a source whose traffic is answered: packets of the exact
                    reverse flows (dst > src, same protocol, swapped ports) / forward packets
                    >= two_way_min_ratio over the last two_way_window_s. TCP data gets ACKs
                    (~0.5); an hping3 UDP flood gets nothing on its 5-tuple (the ICMP port
                    unreachable errors are another flow, protocol 1, and kernel rate-limited).
                    Forward packets include the source's new flows (their first packet goes
                    through Packet-In / Packet-Out, never through a flow counter), so a
                    one-packet-per-flow attack (S5) is not seen as "silent".
Output: {ip: "meter" | "drop" | "release"} = changes to apply this cycle.
Vetoes of this cycle: mem["vetoes"] = [{"ip", "reason", "action"}].
"""
from collections import defaultdict


def _rkey(key):
    """'src>dst/proto/sport/dport' -> key of the reverse flow."""
    try:
        pair, proto, sport, dport = key.split("/")
        src, dst = pair.split(">")
    except ValueError:
        return None
    return f"{dst}>{src}/{proto}/{dport}/{sport}"


def _pair_packets(state):
    """{ip: (forward packets/s, packets/s of the exact reverse flows)} for this cycle."""
    flows = state.get("flows", {})
    fwd, rev = defaultdict(float), defaultdict(float)
    for key, f in flows.items():
        src = f.get("src")
        fwd[src] += f.get("pps", 0.0)
        r = flows.get(_rkey(key))
        if r is not None:
            rev[src] += r.get("pps", 0.0)
    for ip, s in state.get("sources", {}).items():
        fwd[ip] += s.get("new_flows_rate", 0.0)
    return fwd, rev


def _update_two_way(state, t, mem, window):
    """Sliding window of (t, forward packets, reverse packets) per source -> ratio."""
    hist = mem.setdefault("two_way", {})
    fwd, rev = _pair_packets(state)
    dt = state.get("dt", 1.0) or 1.0
    for ip in set(fwd) | set(hist):
        h = hist.setdefault(ip, [])
        h.append((t, fwd.get(ip, 0.0) * dt, rev.get(ip, 0.0) * dt))
        while h and t - h[0][0] >= window:
            h.pop(0)
        if not h:
            del hist[ip]
    ratio = {}
    for ip, h in hist.items():
        f, r = sum(x[1] for x in h), sum(x[2] for x in h)
        ratio[ip] = (r / f) if f > 0 else (float("inf") if r > 0 else 0.0)
    return ratio


def _services(state, servers, attackers, min_clients):
    clients = defaultdict(set)
    for f in state.get("flows", {}).values():
        if f.get("src") not in attackers:
            clients[f.get("dst")].add(f.get("src"))
    return set(servers) | {ip for ip, c in clients.items() if len(c) >= min_clients}


def decide(scores, t, mem, cfg, state=None, servers=()):
    m, d = cfg["mitigation"], cfg["detector"]
    active = mem.setdefault("mitigated", {})      # ip -> {"action", "since", "calm_since"}
    vetoes = mem["vetoes"] = []
    actions = {}

    two_way_on = m.get("two_way_veto", False) and state is not None
    ratio = _update_two_way(state, t, mem, m.get("two_way_window_s", 5.0)) if two_way_on else {}
    min_ratio = m.get("two_way_min_ratio", 0.25)
    services = set()
    if m.get("protect_services", False):
        attackers = {ip for ip in active if ratio.get(ip, 0.0) < min_ratio}
        services = _services(state or {}, servers, attackers, m.get("service_min_clients", 3))

    def veto(ip, action):
        if ip in services:
            vetoes.append({"ip": ip, "reason": "service", "action": action})
            return True
        if two_way_on and ratio.get(ip, 0.0) >= min_ratio:
            vetoes.append({"ip": ip, "reason": "two_way", "action": action,
                           "ratio": round(min(ratio[ip], 1e6), 3)})
            return True
        return False

    silent = {"score": 0.0, "confirmed": False}
    for ip in list(scores) + [ip for ip in active if ip not in scores]:
        s = scores.get(ip, silent)
        cur = active.get(ip)
        if cur is None:
            if s["confirmed"] and s["score"] >= m["act_score"] and not veto(ip, "meter"):
                active[ip] = {"action": "meter", "since": t, "calm_since": None}
                actions[ip] = "meter"
            continue
        if s["score"] < d["release_threshold"]:
            cur["calm_since"] = cur["calm_since"] or t
            if t - cur["calm_since"] >= m["release_after_s"]:
                del active[ip]
                actions[ip] = "release"
            continue
        cur["calm_since"] = None
        if cur["action"] == "meter" and t - cur["since"] >= m["drop_after_s"] and s["score"] >= m["act_score"] \
                and not veto(ip, "drop"):
            cur["action"], cur["since"] = "drop", t
            actions[ip] = "drop"
    return actions
