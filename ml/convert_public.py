#!/usr/bin/env python3
"""Public datasets -> OUR per-source features (owner: M2), for out-of-domain testing.

    python ml/convert_public.py ml/data/insdn/*.csv --out ml/data/insdn_features.csv
    python ml/convert_public.py ml/data/cicddos2019/DrDoS_DNS.csv --out ml/data/cic_dns.csv --max-rows 2000000

Input: CICFlowMeter CSVs (InSDN 2020, CIC-DDoS2019, CIC-IDS2017): one row per FLOW with
~80 columns. Column names differ between datasets (spaces, "Tot Fwd Pkts" vs
"Total Fwd Packets"); they are normalised below.
Output: one row per (source IP, 1 s window), with the controller's features:
  pkt_rate        packets/s sent by the source in the window
  byte_rate       bytes/s sent by the source in the window
  new_flows_rate  flows started by the source in the window
  pkt_per_flow    pkt_rate / active flows
  src_diversity   distinct (dst ip, dst port) of those flows
  label           1 if any of its flows in the window is not BENIGN/Normal
Approximation (write it in the report): a flow's forward packets and bytes are spread
uniformly over its duration, and each window counts the flows active in it. CICFlowMeter
flows are bidirectional and time-limited, OpenFlow counters are not, so the match is
approximate: use this data to TEST a model trained on our runs, not to train it.
"""
import argparse
import csv
import math
import os
from collections import defaultdict
from datetime import datetime

ALIASES = {
    "src": ["src ip", "source ip"],
    "dst": ["dst ip", "destination ip"],
    "dport": ["dst port", "destination port"],
    "ts": ["timestamp"],
    "dur": ["flow duration"],
    "pkts": ["tot fwd pkts", "total fwd packets"],
    "bytes": ["totlen fwd pkts", "total length of fwd packets"],
    "label": ["label"],
}
BENIGN = {"benign", "normal"}
FORMATS = ["%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S",
           "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M:%S %p"]


def parse_ts(v):
    v = v.strip()
    try:
        return float(v)
    except ValueError:
        pass
    for fmt in FORMATS:
        try:
            return datetime.strptime(v, fmt).timestamp()
        except ValueError:
            continue
    return None


def columns(header):
    norm = {h.strip().lower(): h for h in header}
    out = {}
    for k, names in ALIASES.items():
        for n in names:
            if n in norm:
                out[k] = norm[n]
                break
    missing = [k for k in ALIASES if k not in out]
    if missing:
        raise SystemExit(f"columns not found: {missing}. Header starts with: {header[:12]}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--window", type=float, default=1.0)
    ap.add_argument("--max-rows", type=int, default=0, help="stop after this many flows per file (0 = all)")
    a = ap.parse_args()
    acc = defaultdict(lambda: {"pkts": 0.0, "bytes": 0.0, "new": 0, "active": 0, "dsts": set(), "bad": 0})
    n_flows = 0
    for path in a.csv:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            dr = csv.DictReader(f)
            col = columns(dr.fieldnames or [])
            for i, row in enumerate(dr):
                if a.max_rows and i >= a.max_rows:
                    break
                try:
                    t0 = parse_ts(row[col["ts"]])
                    dur = max(float(row[col["dur"]]) / 1e6, 1e-3)          # microseconds -> s
                    pk, by = float(row[col["pkts"]]), float(row[col["bytes"]])
                except (TypeError, ValueError):
                    continue
                if t0 is None or math.isnan(pk) or math.isnan(by):
                    continue
                src, dst, dport = row[col["src"]].strip(), row[col["dst"]].strip(), row[col["dport"]].strip()
                bad = row[col["label"]].strip().lower() not in BENIGN
                w0, w1 = int(t0 // a.window), int((t0 + dur) // a.window)
                for w in range(w0, min(w1, w0 + 300) + 1):                  # cap very long flows
                    lo, hi = max(t0, w * a.window), min(t0 + dur, (w + 1) * a.window)
                    share = max(0.0, hi - lo) / dur
                    s = acc[(src, w)]
                    s["pkts"] += pk * share
                    s["bytes"] += by * share
                    s["active"] += 1
                    s["dsts"].add((dst, dport))
                    s["bad"] += bad
                acc[(src, w0)]["new"] += 1
                n_flows += 1
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    pos = 0
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ip", "window", "pkt_rate", "byte_rate", "new_flows_rate", "pkt_per_flow",
                    "src_diversity", "n_flows", "label"])
        for (ip, win), s in sorted(acc.items()):
            pr = s["pkts"] / a.window
            lab = int(s["bad"] > 0)
            pos += lab
            w.writerow([ip, win, round(pr, 3), round(s["bytes"] / a.window, 3), s["new"] / a.window,
                        round(pr / max(s["active"], 1), 3), len(s["dsts"]), s["active"], lab])
    print(f"{n_flows} flows -> {len(acc)} source-windows ({pos} attack) -> {a.out}")


if __name__ == "__main__":
    main()
