"""Controller application (OS-Ken / Ryu) (glue: owner M1 for rules, M2 for stats).

All decisions are delegated to pipeline.py (pure Python). This file only:
  - talks OpenFlow 1.3 to the switches (rules, stats, meters)
  - feeds raw counters to telemetry.py
  - applies what pipeline.py decides, and logs everything to JSONL

Tables:
  table 0 (GUARD): mitigation rules (prio 100), drop of ARP/IPv6/LLDP noise (prio 50),
                   default prio 0 -> goto table 1
  table 1 (PATH):  per-flow path rules (prio 10), table-miss prio 0 -> controller

Environment:
  SDN_CONFIG   merged config file (run.py writes one per run)   default config/default.yaml
  SDN_VARIANT  variant name, only if SDN_CONFIG is the default file (manual runs)
  SDN_LOG      JSONL output                                       default results/manual/controller.jsonl

Run by hand (from the repo root):
  PYTHONPATH=. ./venv/bin/python -m sdn_mp.launch --variant B2
"""
import os
import time
import zlib

import psutil

from sdn_mp.compat import (CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, BaseApp,
                           ether_types, ethernet, hub, ipv4, ofp_event, ofproto_v1_3, packet,
                           set_ev_cls, tcp, udp)
from sdn_mp import demand
from sdn_mp.config import load_config, variant_file
from sdn_mp.logger import JsonlLogger
from sdn_mp.pipeline import Pipeline
from sdn_mp.telemetry import Telemetry, flow_key
from sdn_mp.topo import Topology

TABLE_GUARD = 0
TABLE_PATH = 1
COOKIE_MASK = 0xFFFFFFFFFFFFFFFF


class SdnMultipath(BaseApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        variant = os.environ.get("SDN_VARIANT")
        self.cfg = load_config(os.environ.get("SDN_CONFIG", "config/default.yaml"),
                               variant_file(variant) if variant else None)
        self.topo = Topology(self.cfg["topology"]["file"])
        self.telemetry = Telemetry(self.topo, self.cfg)
        self.pipeline = Pipeline(self.topo, self.cfg)
        self.log = JsonlLogger(os.environ.get("SDN_LOG", "results/manual/controller.jsonl"))
        self.of = self.cfg["openflow"]
        self.dps = {}              # switch name -> datapath
        self.flows = {}            # key -> {src,dst,proto,sport,dport,path,since,last_move,cookie,fields}
        self.cookie_to_key = {}
        self.meters = set()        # (sw, meter_id) already created
        self.barriers = {}         # (dpid, xid) -> pending install confirmation
        self.install_ms = []       # install latencies confirmed since the last cycle
        self.demand_mem = {}       # sdn_mp.demand peak rates
        self.proc = psutil.Process()
        self.proc.cpu_percent(None)
        self.log.write("start", variant=self.cfg["controller"]["variant"],
                       features=self.cfg["features"], topo=self.topo.name)
        self.monitor = hub.spawn(self._monitor)

    # ================= helpers =================
    def _add_flow(self, dp, table, priority, match, actions=None, inst=None,
                  idle=0, hard=0, cookie=0, flags=0):
        p = dp.ofproto_parser
        if inst is None:
            inst = [p.OFPInstructionActions(dp.ofproto.OFPIT_APPLY_ACTIONS, actions or [])]
        dp.send_msg(p.OFPFlowMod(datapath=dp, table_id=table, priority=priority, match=match,
                                 instructions=inst, idle_timeout=idle, hard_timeout=hard,
                                 cookie=cookie, flags=flags))
        self.telemetry.on_flow_mod()

    def _del_flow_strict(self, dp, table, priority, match, cookie=0):
        ofp, p = dp.ofproto, dp.ofproto_parser
        dp.send_msg(p.OFPFlowMod(datapath=dp, table_id=table, command=ofp.OFPFC_DELETE_STRICT,
                                 priority=priority, match=match, cookie=cookie,
                                 cookie_mask=COOKIE_MASK if cookie else 0,
                                 out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))
        self.telemetry.on_flow_mod()

    def _out_port(self, path, i, dst_host):
        if i == len(path) - 1:
            return dst_host["port"]
        return self.topo.out_port(path[i], path[i + 1])

    @staticmethod
    def _cookie(key):
        return (zlib.crc32(key.encode()) << 16 | 1) & COOKIE_MASK

    def _flows_meta(self, now=None):
        now = now or time.time()
        return {k: {"src": f["src"], "dst": f["dst"], "proto": f["proto"], "sport": f["sport"],
                    "dport": f["dport"], "path": f["path"], "age": now - f["since"],
                    "last_move": f["last_move"]} for k, f in list(self.flows.items())}

    # ================= switch connection =================
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features(self, ev):
        dp = ev.msg.datapath
        ofp, p = dp.ofproto, dp.ofproto_parser
        sw = self.topo.dpid_to_sw.get(dp.id)
        if sw is None:
            self.log.write("error", msg=f"unknown dpid {dp.id}")
            return
        # clean start
        dp.send_msg(p.OFPFlowMod(datapath=dp, table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
                                 out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY, match=p.OFPMatch()))
        # table 0: drop noise (static ARP is set by Mininet), default -> table 1
        for et in (ether_types.ETH_TYPE_ARP, ether_types.ETH_TYPE_IPV6, ether_types.ETH_TYPE_LLDP):
            self._add_flow(dp, TABLE_GUARD, 50, p.OFPMatch(eth_type=et), actions=[])
        self._add_flow(dp, TABLE_GUARD, 0, p.OFPMatch(), inst=[p.OFPInstructionGotoTable(TABLE_PATH)])
        # table 1: table-miss -> controller
        self._add_flow(dp, TABLE_PATH, 0, p.OFPMatch(),
                       actions=[p.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)])
        self.dps[sw] = dp
        self.log.write("switch_up", sw=sw, dpid=dp.id)

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_change(self, ev):
        dp = ev.datapath
        sw = self.topo.dpid_to_sw.get(dp.id)
        if ev.state == DEAD_DISPATCHER and sw in self.dps:
            del self.dps[sw]
            self.log.write("switch_down", sw=sw)

    # ================= new flows =================
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp, p = dp.ofproto, dp.ofproto_parser
        sw = self.topo.dpid_to_sw.get(dp.id)
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype != ether_types.ETH_TYPE_IP:
            return
        ip = pkt.get_protocol(ipv4.ipv4)
        sport = dport = 0
        fields = dict(eth_type=ether_types.ETH_TYPE_IP, ipv4_src=ip.src, ipv4_dst=ip.dst, ip_proto=ip.proto)
        l4 = pkt.get_protocol(tcp.tcp) or pkt.get_protocol(udp.udp)
        if isinstance(l4, tcp.tcp):
            sport, dport = l4.src_port, l4.dst_port
            fields.update(tcp_src=sport, tcp_dst=dport)
        elif isinstance(l4, udp.udp):
            sport, dport = l4.src_port, l4.dst_port
            fields.update(udp_src=sport, udp_dst=dport)
        key = flow_key(ip.src, ip.dst, ip.proto, sport, dport)
        self.telemetry.on_packet_in(ip.src, new_flow=key not in self.flows)

        _, dst_h = self.topo.host_of_ip(ip.dst)
        _, src_h = self.topo.host_of_ip(ip.src)
        if dst_h is None or src_h is None:
            return

        if key not in self.flows:
            path = self.pipeline.new_flow_path(key, src_h["switch"], dst_h["switch"])
            if not path:
                self.log.write("error", msg="no path", flow=key)
                return
            ck = self._cookie(key)
            self.flows[key] = {"src": ip.src, "dst": ip.dst, "proto": ip.proto, "sport": sport,
                               "dport": dport, "path": path, "since": time.time(),
                               "last_move": None, "cookie": ck, "fields": fields, "dst_host": dst_h}
            self.cookie_to_key[ck] = key
            self._install(key, path)
            self.log.write("flow_new", flow=key, path=path)

        # forward this first packet along the path
        f = self.flows[key]
        if sw in f["path"]:
            i = f["path"].index(sw)
            out = self._out_port(f["path"], i, dst_h)
            data = msg.data if msg.buffer_id == ofp.OFP_NO_BUFFER else None
            dp.send_msg(p.OFPPacketOut(datapath=dp, buffer_id=msg.buffer_id,
                                       in_port=msg.match["in_port"],
                                       actions=[p.OFPActionOutput(out)], data=data))

    def _install(self, key, path, old_path=None):
        """Make-before-break: install from the last switch to the first, then remove
        rules on switches that are no longer on the path."""
        f = self.flows[key]
        for i in reversed(range(len(path))):
            dp = self.dps.get(path[i])
            if dp is None:
                self.log.write("error", msg=f"switch {path[i]} not connected", flow=key)
                continue
            p = dp.ofproto_parser
            flags = dp.ofproto.OFPFF_SEND_FLOW_REM if i == 0 else 0
            self._add_flow(dp, TABLE_PATH, self.of["priority_path"], p.OFPMatch(**f["fields"]),
                           actions=[p.OFPActionOutput(self._out_port(path, i, f["dst_host"]))],
                           idle=self.of["idle_timeout_s"], hard=self.of["hard_timeout_s"],
                           cookie=f["cookie"], flags=flags)
        for sw in set(old_path or []) - set(path):
            dp = self.dps.get(sw)
            if dp is not None:
                self._del_flow_strict(dp, TABLE_PATH, self.of["priority_path"],
                                      dp.ofproto_parser.OFPMatch(**f["fields"]), f["cookie"])
        if self.of.get("verify_install", True):
            self._barrier(key, set(path) | set(old_path or []), "reroute" if old_path else "new")

    # ----- install confirmation: a Barrier per touched switch; when every reply is back, the
    #       rules are in the switches. Logged as "install" with the latency (control metric).
    def _barrier(self, key, switches, kind):
        job = {"flow": key, "kind": kind, "t0": time.time(), "left": set()}
        for sw in switches:
            dp = self.dps.get(sw)
            if dp is None:
                continue
            req = dp.ofproto_parser.OFPBarrierRequest(dp)
            dp.send_msg(req)
            self.barriers[(dp.id, req.xid)] = job
            job["left"].add((dp.id, req.xid))

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier_reply(self, ev):
        k = (ev.msg.datapath.id, ev.msg.xid)
        job = self.barriers.pop(k, None)
        if job is None:
            return
        job["left"].discard(k)
        if not job["left"]:
            ms = (time.time() - job["t0"]) * 1000
            self.install_ms.append(ms)
            self.log.write("install", flow=job["flow"], kind=job["kind"], ms=round(ms, 2))

    def _reroute(self, key, new_path, reason):
        f = self.flows.get(key)
        if f is None or new_path == f["path"]:
            return
        old = f["path"]
        f["path"], f["last_move"] = new_path, time.time()
        self._install(key, new_path, old)
        self.telemetry.forget_flow(key)
        self.log.write("reroute", flow=key, old=old, new=new_path, reason=reason)

    @set_ev_cls(ofp_event.EventOFPFlowRemoved, MAIN_DISPATCHER)
    def flow_removed(self, ev):
        msg = ev.msg
        ofp = msg.datapath.ofproto
        if msg.reason not in (ofp.OFPRR_IDLE_TIMEOUT, ofp.OFPRR_HARD_TIMEOUT):
            return
        key = self.cookie_to_key.get(msg.cookie)
        sw = self.topo.dpid_to_sw.get(msg.datapath.id)
        if key and key in self.flows and self.flows[key]["path"][0] == sw:
            self.flows.pop(key)
            self.cookie_to_key.pop(msg.cookie, None)
            self.telemetry.forget_flow(key)
            self.log.write("flow_end", flow=key, bytes=msg.byte_count, duration=msg.duration_sec)

    # ================= link failures =================
    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status(self, ev):
        msg = ev.msg
        ofp = msg.datapath.ofproto
        sw = self.topo.dpid_to_sw.get(msg.datapath.id)
        lid = self.topo.port_to_link.get((sw, msg.desc.port_no))
        if lid is None:
            return
        up = not (msg.desc.state & ofp.OFPPS_LINK_DOWN) and msg.reason != ofp.OFPPR_DELETE
        l = self.topo.links[lid]
        if l["up"] == up:
            return
        self.topo.set_link_up(l["u"], l["v"], up)
        self.log.write("port_status", link=lid, up=up)
        if not up:
            for key, new in self.pipeline.reroute_broken({"flows": self._flows_meta()}).items():
                self._reroute(key, new, "link_down")

    # ================= mitigation =================
    def _mitigate(self, ip, action):
        _, h = self.topo.host_of_ip(ip)
        if h is None or h["switch"] not in self.dps:
            return
        dp = self.dps[h["switch"]]
        ofp, p = dp.ofproto, dp.ofproto_parser
        match = p.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_src=ip)
        prio = self.of["priority_mitigation"]
        mid = int(ip.split(".")[-1]) + 1
        if action == "meter":
            cmd = ofp.OFPMC_MODIFY if (h["switch"], mid) in self.meters else ofp.OFPMC_ADD
            dp.send_msg(p.OFPMeterMod(datapath=dp, command=cmd, flags=ofp.OFPMF_KBPS, meter_id=mid,
                                      bands=[p.OFPMeterBandDrop(rate=self.cfg["mitigation"]["meter_rate_kbps"],
                                                                burst_size=0)]))
            self.meters.add((h["switch"], mid))
            self._add_flow(dp, TABLE_GUARD, prio, match,
                           inst=[p.OFPInstructionMeter(mid, ofp.OFPIT_METER),
                                 p.OFPInstructionGotoTable(TABLE_PATH)])
        elif action == "drop":
            self._add_flow(dp, TABLE_GUARD, prio, match, inst=[])
        elif action == "release":
            self._del_flow_strict(dp, TABLE_GUARD, prio, match)
            if (h["switch"], mid) in self.meters:
                dp.send_msg(p.OFPMeterMod(datapath=dp, command=ofp.OFPMC_DELETE, flags=0,
                                          meter_id=mid, bands=[]))
                self.meters.discard((h["switch"], mid))
        self.log.write("mitigation", src=ip, action=action, sw=h["switch"])

    # ================= statistics =================
    def _monitor(self):
        delta = self.cfg["controller"]["delta_s"]
        host_switches = {h["switch"] for h in self.topo.hosts.values()}
        while True:
            for sw, dp in list(self.dps.items()):
                ofp, p = dp.ofproto, dp.ofproto_parser
                dp.send_msg(p.OFPPortStatsRequest(dp, 0, ofp.OFPP_ANY))
                if sw in host_switches:
                    dp.send_msg(p.OFPFlowStatsRequest(dp, 0, TABLE_PATH, ofp.OFPP_ANY, ofp.OFPG_ANY,
                                                      0, 0, p.OFPMatch()))
            hub.sleep(delta)
            try:
                self._cycle()
            except Exception as e:  # never kill the monitor thread
                self.log.write("error", msg=f"cycle failed: {e!r}")

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply(self, ev):
        sw = self.topo.dpid_to_sw.get(ev.msg.datapath.id)
        now = time.time()
        for s in ev.msg.body:
            self.telemetry.on_port_stats(sw, s.port_no, now, s.tx_bytes, s.rx_bytes,
                                         s.tx_packets, s.rx_packets, s.tx_dropped)

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_reply(self, ev):
        sw = self.topo.dpid_to_sw.get(ev.msg.datapath.id)
        now = time.time()
        for s in ev.msg.body:
            key = self.cookie_to_key.get(s.cookie)
            if key and key in self.flows and self.flows[key]["path"][0] == sw:
                self.telemetry.on_flow_stats(key, now, s.byte_count, s.packet_count)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, MAIN_DISPATCHER)
    def error_msg(self, ev):
        m = ev.msg
        self.log.write("error", msg="ofp_error", type=m.type, code=m.code,
                       sw=self.topo.dpid_to_sw.get(m.datapath.id))

    def _rule_count(self):
        """Rules the controller has installed: per-flow path rules + mitigation rules
        (+ 5 base rules per switch). Flow-table size is a cost of per-flow routing (H6, S5)."""
        return sum(len(f["path"]) for f in list(self.flows.values())) + len(self.meters) + 5 * len(self.dps)

    # ================= one control cycle =================
    def _cycle(self):
        # OS-Ken 5 runs handlers on native threads: everything this monitor thread iterates
        # that a handler may grow (flows, barriers, new_flows) is iterated over a list() copy
        t = time.time()
        c0 = time.perf_counter()
        state = self.telemetry.build_state(t, self._flows_meta(t))
        state = demand.estimate(state, self.demand_mem, self.cfg)
        for k, job in list(self.barriers.items()):        # switch gone: forget its barriers
            if t - job["t0"] > 5.0:
                self.barriers.pop(k, None)
                if not any(j is job for j in list(self.barriers.values())):
                    self.log.write("error", msg="install not confirmed after 5 s", flow=job["flow"])
        dec = self.pipeline.step(state)
        for key, new in dec["changes"].items():
            self._reroute(key, new, "optimizer")
        for ip, action in dec["mitigation"].items():
            self._mitigate(ip, action)
        rec = {"t": t, "decision": {"changes": dec["changes"], "mitigation": dec["mitigation"]},
               "info": dec["info"], "timings": dec["timings"],
               "cycle_s": time.perf_counter() - c0,
               "cpu": self.proc.cpu_percent(None), "rss_mb": self.proc.memory_info().rss / 2**20,
               "n_flows": len(self.flows), "n_rules": self._rule_count(),
               "install_ms": self.install_ms, "pending_barriers": len(self.barriers)}
        self.install_ms = []
        if self.cfg["logging"].get("log_state_every_cycle", True):
            rec["state"] = state
        self.log.write("cycle", **rec)
