#!/usr/bin/env python3
"""Show what the controller decides, in plain words, while a run is going (or after).

    python3 tools/watch.py results/t1/S4/B5/seed1/controller.jsonl          # follow live
    python3 tools/watch.py results/t1/S4/B5/seed1/controller.jsonl --once   # read once, then summary

Run it in a second terminal on the Linux PC. Every line = one decision or event:
  NEW FLOW   first packet of a flow -> path chosen
  REROUTE    a flow moved to another path (why: optimizer | link_down)
  SUSPECT    detector score crossed alert_threshold (0.6)
  CONFIRMED  suspect for confirm_windows (3) cycles in a row
  METER/DROP/RELEASE   mitigation rule sent to the ingress switch
  LINK DOWN/UP, ERROR
Cycles with no decision are not printed; a heartbeat line comes every 10 s.
"""
import argparse
import json
import os
import sys
import time
from collections import Counter


def short(key):
    # "10.0.0.1>10.0.0.200/6/40000/5201" -> "10.0.0.1:40000 > .200:5201 tcp"
    try:
        pair, proto, sp, dp = key.split("/")
        s, d = pair.split(">")
        pn = {"6": "tcp", "17": "udp", "1": "icmp"}.get(proto, proto)
        return f"{s}:{sp} > {d}:{dp} {pn}"
    except ValueError:
        return key


def p(path):
    return "-".join(path or [])


class Viewer:
    def __init__(self):
        self.t0 = None
        self.flags = {}          # ip -> "suspect" | "confirmed"
        self.count = Counter()
        self.last_beat = -1e9

    def rel(self, t):
        if self.t0 is None:
            self.t0 = t
        return t - self.t0

    def show(self, rec):
        t = self.rel(rec.get("t", 0.0))
        typ = rec.get("type")
        out = []
        if typ == "start":
            out.append(f"START      variant={rec.get('variant')}")
        elif typ in ("switch_up", "switch_down"):
            out.append(f"{typ.upper():10s} {rec.get('sw')}")
        elif typ == "flow_new":
            self.count["flow_new"] += 1
            out.append(f"NEW FLOW   {short(rec['flow'])}  path {p(rec.get('path'))}")
        elif typ == "reroute":
            self.count["reroute_" + rec.get("reason", "?")] += 1
            out.append(f"REROUTE    {short(rec['flow'])}  {p(rec.get('old'))} -> {p(rec.get('new'))}"
                       f"  (why: {rec.get('reason')})")
        elif typ == "flow_end":
            out.append(f"FLOW END   {short(rec['flow'])}  {rec.get('bytes', 0) / 1e6:.1f} MB")
        elif typ == "port_status":
            out.append(f"LINK {'UP  ' if rec.get('up') else 'DOWN'}  {rec.get('link')}")
        elif typ == "mitigation":
            self.count[rec.get("action")] += 1
            out.append(f"{rec.get('action', '?').upper():10s} source {rec.get('src')} at {rec.get('sw')}")
        elif typ == "error":
            self.count["error"] += 1
            out.append(f"ERROR      {rec.get('msg')} {rec.get('flow', '')}")
        elif typ == "cycle":
            self.count["cycle"] += 1
            info = rec.get("info", {})
            for ip, s in (info.get("scores") or {}).items():
                new = "confirmed" if s.get("confirmed") else "suspect" if s.get("suspect") else None
                if new != self.flags.get(ip):
                    if new:
                        out.append(f"{new.upper():10s} source {ip}  score {s.get('score', 0):.2f}")
                    elif ip in self.flags:
                        out.append(f"CLEARED    source {ip}  score {s.get('score', 0):.2f}")
                    self.flags[ip] = new
            if t - self.last_beat >= 10:
                self.last_beat = t
                links = (rec.get("state") or {}).get("links", {})
                hot = sorted(((l["util"], lid) for lid, l in links.items() if l.get("up")), reverse=True)[:3]
                hot_s = "  ".join(f"{lid} {u:.0%}" for u, lid in hot)
                out.append(f"·· cycle  flows={rec.get('n_flows', '?')}  busiest: {hot_s}"
                           f"  cycle {rec.get('cycle_s', 0) * 1000:.0f} ms")
        for line in out:
            print(f"t={t:6.1f}s  {line}", flush=True)

    def summary(self):
        c = self.count
        print("\nSUMMARY  cycles={}  new flows={}  reroutes: optimizer={} link_down={}  "
              "meter={} drop={} release={}  errors={}".format(
                  c["cycle"], c["flow_new"], c["reroute_optimizer"], c["reroute_link_down"],
                  c["meter"], c["drop"], c["release"], c["error"]))


def lines(path, follow):
    while not os.path.exists(path):
        if not follow:
            sys.exit(f"no file {path}")
        time.sleep(0.5)
    with open(path, encoding="utf-8") as f:
        while True:
            line = f.readline()
            if line:
                if line.strip():
                    yield line
            elif follow:
                time.sleep(0.3)
            else:
                return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--once", action="store_true", help="read the file once and print a summary")
    a = ap.parse_args()
    v = Viewer()
    try:
        for line in lines(a.log, follow=not a.once):
            try:
                v.show(json.loads(line))
            except json.JSONDecodeError:
                continue
    except KeyboardInterrupt:
        pass
    v.summary()


if __name__ == "__main__":
    main()
