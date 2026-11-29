"""Telemetry (owner: M2). Pure Python: turns raw OpenFlow counters into the STATE dict.

The controller (app.py) only feeds raw counters in; this module computes rates.
That way the same code is tested offline on Windows.

STATE (one per cycle, this is the frozen interface every module reads):
{
  "t": float epoch seconds,
  "dt": float seconds since previous cycle,
  "links": {"s1-s2": {"u","v","cap_mbps","delay_ms","up",
                       "bps","util","loss","q","age"}},
  "flows": {flowkey: {"src","dst","proto","sport","dport","path":[sw..],
                      "bps","pps","age","last_move"}},
  "sources": {ip: {"byte_rate","pkt_rate","n_flows","new_flows_rate","pkt_per_flow",
                   "src_diversity" (distinct destination ip:port of the source's flows)}},
  "control": {"packet_in_rate","flow_mod_rate"},
  "feedback": {}   # filled by feedback.py (B6): {"src>dst": {rtt_p95_ms, loss, n, t, age, agent}}
}
"""
from collections import defaultdict


def flow_key(src, dst, proto, sport=0, dport=0):
    return f"{src}>{dst}/{proto}/{sport}/{dport}"


class Telemetry:
    def __init__(self, topo, cfg):
        self.topo = topo
        self.cfg = cfg
        self.stale_after = cfg["controller"]["stale_after_s"]
        self.port_samples = {}      # (sw, port) -> [prev, cur]  each = dict(t, tx_b, rx_b, tx_p, rx_p, drop)
        self.flow_samples = {}      # key -> [prev, cur]  each = dict(t, bytes, pkts)
        self.new_flows = defaultdict(int)   # src ip -> count since last cycle
        self.packet_in = 0
        self.flow_mods = 0
        self.last_cycle_t = None

    # ---------- raw inputs (called by app.py or by the replay tool) ----------
    def on_port_stats(self, sw, port, t, tx_bytes, rx_bytes, tx_packets, rx_packets, tx_dropped=0):
        s = dict(t=t, tx_b=tx_bytes, rx_b=rx_bytes, tx_p=tx_packets, rx_p=rx_packets, drop=tx_dropped)
        hist = self.port_samples.setdefault((sw, port), [None, None])
        hist[0], hist[1] = hist[1], s

    def on_flow_stats(self, key, t, byte_count, packet_count):
        s = dict(t=t, bytes=byte_count, pkts=packet_count)
        hist = self.flow_samples.setdefault(key, [None, None])
        hist[0], hist[1] = hist[1], s

    def on_packet_in(self, src_ip, new_flow=True):
        self.packet_in += 1
        if new_flow:
            self.new_flows[src_ip] += 1

    def on_flow_mod(self, n=1):
        self.flow_mods += n

    def forget_flow(self, key):
        self.flow_samples.pop(key, None)

    # ---------- helpers ----------
    @staticmethod
    def _delta(prev, cur, field):
        """Counter delta; a negative delta means the counter restarted (rule re-installed)."""
        if prev is None or cur is None:
            return None, False
        d = cur[field] - prev[field]
        if d < 0:
            return cur[field], True
        return d, False

    # ---------- output ----------
    def build_state(self, t, flows_meta):
        dt = (t - self.last_cycle_t) if self.last_cycle_t else self.cfg["controller"]["delta_s"]
        self.last_cycle_t = t
        state = {"t": t, "dt": dt, "links": {}, "flows": {}, "sources": {},
                 "control": {}, "feedback": {}}

        for lid, l in self.topo.links.items():
            prev, cur = self.port_samples.get((l["u"], l["u_port"]), [None, None])
            rx_prev, rx_cur = self.port_samples.get((l["v"], l["v_port"]), [None, None])
            bps, util, loss, q, age = 0.0, 0.0, 0.0, 0.0, None
            if cur is not None:
                age = t - cur["t"]
                dtx, restarted = self._delta(prev, cur, "tx_b")
                if dtx is not None and cur["t"] > prev["t"]:
                    bps = 8.0 * dtx / (cur["t"] - prev["t"])
                    util = bps / (l["cap_mbps"] * 1e6)
                    q = 0.5 if restarted else 1.0
                dtp, _ = self._delta(prev, cur, "tx_p")
                drp, _ = self._delta(rx_prev, rx_cur, "rx_p")
                if dtp and drp is not None:
                    loss = max(0.0, min(1.0, (dtp - drp) / dtp))
                if age > self.stale_after:
                    q = 0.0
            state["links"][lid] = {"u": l["u"], "v": l["v"], "cap_mbps": l["cap_mbps"],
                                   "delay_ms": l["delay_ms"], "up": l["up"],
                                   "bps": bps, "util": util, "loss": loss, "q": q, "age": age}

        src_acc = defaultdict(lambda: {"byte_rate": 0.0, "pkt_rate": 0.0, "n_flows": 0})
        src_dsts = defaultdict(set)         # src ip -> distinct (dst ip, dst port) it talks to
        for key, meta in flows_meta.items():
            prev, cur = self.flow_samples.get(key, [None, None])
            bps = pps = 0.0
            if cur is not None and prev is not None and cur["t"] > prev["t"]:
                db, _ = self._delta(prev, cur, "bytes")
                dp, _ = self._delta(prev, cur, "pkts")
                span = cur["t"] - prev["t"]
                bps, pps = 8.0 * db / span, dp / span
            f = dict(meta)
            f.update(bps=bps, pps=pps)
            state["flows"][key] = f
            a = src_acc[meta["src"]]
            a["byte_rate"] += bps / 8.0
            a["pkt_rate"] += pps
            a["n_flows"] += 1
            src_dsts[meta["src"]].add((meta.get("dst"), meta.get("dport")))

        new_flows, self.new_flows = self.new_flows, defaultdict(int)   # swap: packet-in thread
        for ip in set(src_acc) | set(new_flows):                           # keeps counting meanwhile
            a = src_acc[ip]
            a["new_flows_rate"] = new_flows.get(ip, 0) / dt if dt > 0 else 0.0
            a["pkt_per_flow"] = a["pkt_rate"] / a["n_flows"] if a["n_flows"] else 0.0
            a["src_diversity"] = float(len(src_dsts.get(ip, ())))
            state["sources"][ip] = dict(a)

        state["control"] = {"packet_in_rate": self.packet_in / dt if dt > 0 else 0.0,
                            "flow_mod_rate": self.flow_mods / dt if dt > 0 else 0.0}
        self.packet_in = 0
        self.flow_mods = 0
        return state
