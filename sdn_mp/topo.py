"""Topology model shared by the controller, Mininet and offline tools.

Links are DIRECTED in the model: a physical link s1<->s2 gives "s1-s2" and "s2-s1",
each with its own capacity, counters and utilisation.
"""
import os

import networkx as nx
import yaml

from .config import REPO


def link_id(u, v):
    return f"{u}-{v}"


class Topology:
    def __init__(self, path):
        if not os.path.isabs(path):
            path = os.path.join(REPO, path)
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.name = data.get("name", "topo")
        self.switches = data["switches"]                      # name -> {dpid}
        self.hosts = data["hosts"]                            # name -> {ip, mac, switch, port, role}
        self.host_link = data.get("host_link", {"bw_mbps": 100, "delay_ms": 0.5})
        self.raw_links = data["links"]
        self.traffic = data.get("traffic", {})                # optional per-scenario traffic (T2+)
        self.dpid_to_sw = {v["dpid"]: k for k, v in self.switches.items()}
        self.ip_to_host = {h["ip"]: name for name, h in self.hosts.items()}
        # directed link table
        self.links = {}                                       # "u-v" -> dict
        self.port_to_link = {}                                # (u, port) -> "u-v"
        for l in self.raw_links:
            for u, up, v, vp in ((l["a"], l["a_port"], l["b"], l["b_port"]),
                                 (l["b"], l["b_port"], l["a"], l["a_port"])):
                lid = link_id(u, v)
                self.links[lid] = {"u": u, "v": v, "u_port": up, "v_port": vp,
                                   "cap_mbps": float(l["bw_mbps"]),
                                   "delay_ms": float(l["delay_ms"]), "up": True}
                self.port_to_link[(u, up)] = lid

    # ---------- graph ----------
    def graph(self, only_up=True):
        g = nx.DiGraph()
        g.add_nodes_from(self.switches)
        for lid, l in self.links.items():
            if only_up and not l["up"]:
                continue
            g.add_edge(l["u"], l["v"], lid=lid, delay_ms=l["delay_ms"],
                       cap_mbps=l["cap_mbps"])
        return g

    def set_link_up(self, u, v, up):
        """Mark both directions of a physical link up/down."""
        for lid in (link_id(u, v), link_id(v, u)):
            if lid in self.links:
                self.links[lid]["up"] = up

    # ---------- helpers ----------
    def host_of_ip(self, ip):
        name = self.ip_to_host.get(ip)
        return (name, self.hosts[name]) if name else (None, None)

    def out_port(self, u, v):
        return self.links[link_id(u, v)]["u_port"]

    def path_links(self, path):
        return [link_id(path[i], path[i + 1]) for i in range(len(path) - 1)]

    def is_host_port(self, sw, port):
        return (sw, port) not in self.port_to_link
