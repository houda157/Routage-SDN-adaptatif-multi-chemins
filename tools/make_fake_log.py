#!/usr/bin/env python3
"""Generate a SYNTHETIC controller log for T1, so Windows members can test their modules
before the first real log exists (Friday 12:00). Replace it with a real one ASAP.

    python tools/make_fake_log.py --out results/fake/controller.jsonl --seconds 120

Story: 10 legit TCP flows h1..h4 -> srv all on path A (like B0), 2.6 Mbit/s demand each,
path A saturated; from t = 40 s, a1 and a2 flood srv at ~8 Mbit/s / 1000 pkt/s each.
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp.logger import JsonlLogger  # noqa: E402
from sdn_mp.telemetry import flow_key  # noqa: E402
from sdn_mp.topo import Topology       # noqa: E402

PATH_A = ["s1", "s2", "s6"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/fake/controller.jsonl")
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--attack-at", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    topo = Topology("topos/t1.yaml")
    if os.path.exists(a.out):
        os.remove(a.out)
    log = JsonlLogger(a.out)
    hosts = ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"]
    flows = {}
    for i in range(10):
        src = hosts[i % 4]
        k = flow_key(src, "10.0.0.200", 6, 40000 + i, 5201 + i)
        flows[k] = {"src": src, "dst": "10.0.0.200", "proto": 6, "sport": 40000 + i,
                    "dport": 5201 + i, "path": PATH_A, "demand": 2.6e6}
    attackers = {}
    t0 = 1_700_000_000.0
    for s in range(a.seconds):
        t = t0 + s
        if s == a.attack_at:
            for j, ip in enumerate(["10.0.0.101", "10.0.0.102"]):
                k = flow_key(ip, "10.0.0.200", 17, 40000, 80)
                attackers[k] = {"src": ip, "dst": "10.0.0.200", "proto": 17, "sport": 40000,
                                "dport": 80, "path": PATH_A, "demand": 8e6, "pps": 1000}
        all_f = {**flows, **attackers}
        load = {}
        for f in all_f.values():
            for i in range(len(f["path"]) - 1):
                lid = f"{f['path'][i]}-{f['path'][i + 1]}"
                load[lid] = load.get(lid, 0.0) + f["demand"]
        links = {}
        for lid, l in topo.links.items():
            cap = l["cap_mbps"] * 1e6
            offered = load.get(lid, 0.0)
            bps = min(offered, cap) * rnd.uniform(0.95, 1.0)
            links[lid] = {"u": l["u"], "v": l["v"], "cap_mbps": l["cap_mbps"], "delay_ms": l["delay_ms"],
                          "up": True, "bps": bps, "util": bps / cap,
                          "loss": max(0.0, (offered - cap) / offered) if offered > cap else 0.0,
                          "q": 1.0, "age": 0.2}
        fstate, sources = {}, {}
        for k, f in all_f.items():
            share = min(1.0, (topo.links["s1-s2"]["cap_mbps"] * 1e6) / max(load.get("s1-s2", 1), 1))
            bps = f["demand"] * share * rnd.uniform(0.9, 1.1)
            pps = f.get("pps", bps / 8 / 1400) * rnd.uniform(0.9, 1.1)
            fstate[k] = {kk: f[kk] for kk in ("src", "dst", "proto", "sport", "dport", "path")}
            fstate[k].update(bps=bps, pps=pps, age=float(s), last_move=None)
            src = sources.setdefault(f["src"], {"byte_rate": 0.0, "pkt_rate": 0.0, "n_flows": 0,
                                                "new_flows_rate": 0.0})
            src["byte_rate"] += bps / 8
            src["pkt_rate"] += pps
            src["n_flows"] += 1
        for src in sources.values():
            src["pkt_per_flow"] = src["pkt_rate"] / src["n_flows"]
        state = {"t": t, "dt": 1.0, "links": links, "flows": fstate, "sources": sources,
                 "control": {"packet_in_rate": 2.0 if s != a.attack_at else 4.0, "flow_mod_rate": 0.0},
                 "feedback": {}}
        log.write("cycle", t=t, state=state)
    log.close()
    print(f"wrote {a.seconds} cycles to {a.out}")


if __name__ == "__main__":
    main()
