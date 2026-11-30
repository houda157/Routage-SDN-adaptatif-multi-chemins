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
import sys
from collections import defaultdict
from datetime import datetime

ALIASES = {
    "src": ["src ip", "source ip", "source"],
    "dst": ["dst ip", "destination ip", "destination"],
    "dport": ["dst port", "destination port", "dport"],
    "ts": ["timestamp", "start time", "flow start time", "time"],
    "dur": ["flow duration", "duration"],
    "pkts": ["tot fwd pkts", "total fwd packets", "fwd packets", "tot fwd packets"],
    "bytes": ["totlen fwd pkts", "total length of fwd packets", "fwd bytes", "tot fwd bytes",
              "total fwd bytes", "totlen fwd bytes"],
    "label": ["label", "class"],
}
DUR_SCALE = {"us": 1e6, "ms": 1e3, "s": 1.0}   # raw unit -> seconds divisor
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
    norm = {}
    for h in header:
        if h is None:
            continue
        norm[h.replace("\ufeff", "").strip().lower()] = h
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
    ap.add_argument("--dur-unit", choices=sorted(DUR_SCALE), default="us",
                    help="unit of the 'Flow Duration' column (CICFlowMeter = us)")
    a = ap.parse_args()
    scale = DUR_SCALE[a.dur_unit]
    acc = defaultdict(lambda: {"pkts": 0.0, "bytes": 0.0, "new": 0, "active": 0, "dsts": set(), "bad": 0})
    n_flows = 0
    for path in a.csv:
        truncated = False
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            dr = csv.DictReader(f)
            col = columns(dr.fieldnames or [])
            for i, row in enumerate(dr):
                if a.max_rows and i >= a.max_rows:
                    truncated = True
                    break
                try:
                    t0 = parse_ts(row[col["ts"]])
                    dur_raw = float(row[col["dur"]])
                    pk, by = float(row[col["pkts"]]), float(row[col["bytes"]])
                except (TypeError, ValueError):
                    continue
                if t0 is None or not (math.isfinite(t0) and math.isfinite(dur_raw)
                                      and math.isfinite(pk) and math.isfinite(by)):
                    continue
                dur = max(dur_raw / scale, 1e-3)                        # -> seconds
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
        if truncated:
            print(f"warning: {path}: stopped after {a.max_rows} flows (--max-rows)", file=sys.stderr)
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
