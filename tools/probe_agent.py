#!/usr/bin/env python3
"""End-to-end probe agent (owner: M2), variant B6, study sections 7 and 26.

Runs INSIDE a Mininet host (run.py starts one per legit host). It pings the host's server
every probe_interval_s and, every window_s, appends one JSON line to
<dir>/<host>.jsonl:
    {"t", "agent", "src", "dst", "rtt_p50_ms", "rtt_p95_ms", "loss", "n"}
The controller reads these files (sdn_mp/feedback.py). The agent can only REPORT: it never
asks for a mitigation, and its data is ignored when stale or implausible.

Faulty modes, for scenario S10:
    --mode ok      normal
    --mode lie     reports RTT x 10 and 20 % loss (a broken or malicious agent)
    --mode silent  writes nothing (a dead agent)

    python3 tools/probe_agent.py --host h1 --src 10.0.0.1 --dst 10.0.0.200 --dir results/.../feedback
"""
import argparse
import json
import os
import re
import subprocess
import time

RTT_RE = re.compile(r"icmp_seq=(\d+).*time=([\d.]+) ms")


def pct(v, q):
    v = sorted(v)
    if not v:
        return None
    i = (len(v) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--interval", type=float, default=0.5)
    ap.add_argument("--window", type=float, default=5.0)
    ap.add_argument("--mode", choices=["ok", "lie", "silent"], default="ok")
    ap.add_argument("--fault-start", type=float, default=0.0, help="seconds before the fault mode starts")
    ap.add_argument("--fault-duration", type=float, default=1e9)
    ap.add_argument("--duration", type=float, default=1e9)
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    out = open(os.path.join(a.dir, f"{a.host}.jsonl"), "a", buffering=1)
    ping = subprocess.Popen(["ping", "-n", "-O", "-i", str(a.interval), a.dst], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, bufsize=1)
    t_start = time.time()
    win_start, rtts, seqs = t_start, [], []
    try:
        for line in ping.stdout:
            now = time.time()
            m = RTT_RE.search(line)
            if m:
                seqs.append(int(m.group(1)))
                rtts.append(float(m.group(2)))
            if now - win_start < a.window:
                if now - t_start > a.duration:
                    break
                continue
            expected = max(1, int(round(a.window / a.interval)))
            rec = {"t": now, "agent": a.host, "src": a.src, "dst": a.dst,
                   "rtt_p50_ms": pct(rtts, 0.5), "rtt_p95_ms": pct(rtts, 0.95),
                   "loss": max(0.0, 1.0 - len(rtts) / expected), "n": len(rtts)}
            el = now - t_start
            faulty = a.fault_start <= el < a.fault_start + a.fault_duration
            mode = a.mode if faulty else "ok"
            if mode == "lie" and rec["rtt_p95_ms"] is not None:
                rec["rtt_p50_ms"] *= 10
                rec["rtt_p95_ms"] *= 10
                rec["loss"] = max(rec["loss"], 0.2)
            if mode != "silent":
                out.write(json.dumps(rec) + "\n")
            win_start, rtts, seqs = now, [], []
            if el > a.duration:
                break
    finally:
        ping.terminate()


if __name__ == "__main__":
    main()
