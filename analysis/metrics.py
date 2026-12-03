"""Per-run metrics (owner: M5), study section 35. Runs anywhere once results/ is copied over.

    python analysis/metrics.py results/t1/S4/B5/seed1        # print the metrics of one run
    python analysis/metrics.py --all results                 # -> figures/runs.csv (one row per run)

One run directory = meta.json, config.yaml, controller.jsonl, iperf_<host>_<port>.json, ping_<host>.txt.
Every metric is computed inside the MEASUREMENT WINDOW [warmup_s, warmup_s + duration_s]
(seconds from traffic start) unless its name says otherwise. Definitions (for the report):

QoS
  goodput_mbps        mean over seconds of the summed legit iperf3 receive rate
  goodput_post_mbps   same, only after the main event (t >= event_t0_s)
  rtt_p50_ms/p95_ms   ping RTT percentiles of the probe host; jitter_ms = mean |RTT_i - RTT_i-1|
  ping_loss           1 - replies / requests (icmp_seq gaps)
  outage_s            longest time without a ping reply (S8: service interruption)
Stability
  reroutes, reroutes_per_min, route_lifetime_s (mean time a flow keeps a path)
Security (attackers = hosts with role attacker in the topology)
  detect_delay_s      first SUSPECT on an attacker - attack start (event_t0_s); NaN if never
  mitigate_delay_s    first meter/drop on an attacker - attack start
  fp_suspect_s        legit source-seconds marked suspect (false positives)
  fp_mitigations      meter/drop actions on legit sources (must be 0)
  precision, recall, fpr   over source-seconds (positive = attacker while the attack runs)
  exposure            share of legit flow-seconds whose path shares a link with attack traffic
Control cost
  cycle_p50_ms, cycle_p95_ms, cpu_mean, rss_max_mb, flow_mod_rate, packet_in_rate, errors
"""
import argparse
import csv
import glob
import json
import math
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yaml  # noqa: E402

from sdn_mp.logger import read_jsonl, resolve_jsonl  # noqa: E402
from sdn_mp.topo import Topology      # noqa: E402

NAN = float("nan")
PING_RE = re.compile(r"^\[(?P<ts>[\d.]+)\].*icmp_seq=(?P<seq>\d+).*time=(?P<rtt>[\d.]+) ms")


def pct(values, q):
    if not values:
        return NAN
    v = sorted(values)
    i = (len(v) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def mean(values):
    return sum(values) / len(values) if values else NAN


def load_run(run_dir):
    meta = json.load(open(os.path.join(run_dir, "meta.json")))
    cfg = yaml.safe_load(open(os.path.join(run_dir, "config.yaml")))
    topo = Topology(cfg["topology"]["file"])
    roles = {h["ip"]: h["role"] for h in topo.hosts.values()}
    names = {n: h["role"] for n, h in topo.hosts.items()}
    return meta, cfg, topo, roles, names


# ---------------- QoS from iperf3 / ping ----------------
def read_iperf_json(path):
    """iperf3 -J output. An interrupted iperf3 can print a junk line before the JSON
    ("iperf_json_finish: pthread_mutex_lock: Success") and another one after it, so
    json.load fails on a file whose data is intact: decode the first JSON object only.
    Returns None for a file that holds no JSON object at all."""
    try:
        with open(path, errors="replace") as f:
            text = f.read()
        i = text.find("{")
        if i < 0:
            return None
        data, _ = json.JSONDecoder().raw_decode(text[i:])
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def goodput(run_dir, meta, names):
    lo, hi, t0 = meta["warmup_s"], meta["warmup_s"] + meta["duration_s"], meta["event_t0_s"]
    per_s = defaultdict(float)
    for path in glob.glob(os.path.join(run_dir, "iperf_*.json")):
        host = os.path.basename(path).split("_")[1]
        if names.get(host) != "legit":
            continue
        data = read_iperf_json(path)
        if data is None:
            continue
        start = data.get("start", {}).get("timestamp", {}).get("timesecs") or meta["t_start"]
        for iv in data.get("intervals", []):
            s = iv["sum"]
            t_rel = start - meta["t_start"] + s["end"]
            if lo <= t_rel <= hi:
                per_s[int(t_rel)] += s["bits_per_second"] / 1e6
    allv = [v for t, v in per_s.items()]
    post = [v for t, v in per_s.items() if t >= t0]
    return mean(allv), mean(post)


def ping_stats(run_dir, meta):
    lo, hi = meta["warmup_s"], meta["warmup_s"] + meta["duration_s"]
    out = dict(rtt_p50_ms=NAN, rtt_p95_ms=NAN, jitter_ms=NAN, ping_loss=NAN, outage_s=NAN)
    files = glob.glob(os.path.join(run_dir, "ping_*.txt"))
    if not files:
        return out
    pts = []
    for line in open(files[0], errors="replace"):
        m = PING_RE.match(line.strip())
        if m:
            t_rel = float(m["ts"]) - meta["t_start"]
            if lo <= t_rel <= hi:
                pts.append((t_rel, int(m["seq"]), float(m["rtt"])))
    if not pts:
        out.update(ping_loss=1.0, outage_s=hi - lo)
        return out
    rtts = [p[2] for p in pts]
    seqs = [p[1] for p in pts]
    times = [lo] + [p[0] for p in pts] + [hi]
    out.update(rtt_p50_ms=pct(rtts, 0.5), rtt_p95_ms=pct(rtts, 0.95),
               jitter_ms=mean([abs(a - b) for a, b in zip(rtts[1:], rtts)]),
               ping_loss=max(0.0, 1 - len(set(seqs)) / (max(seqs) - min(seqs) + 1)),
               outage_s=max(b - a for a, b in zip(times, times[1:])))
    return out


# ---------------- controller log ----------------
def controller_metrics(run_dir, meta, cfg, topo, roles):
    t_start = meta["t_start"]
    lo, hi, t0 = meta["warmup_s"], meta["warmup_s"] + meta["duration_s"], meta["event_t0_s"]
    attack_events = [e for e in meta.get("events", []) if e.get("label", "").startswith("attack")]
    attack_start = min((e["t_rel"] for e in attack_events), default=None)
    attackers = {ip for ip, r in roles.items() if r == "attacker"}
    legit = {ip for ip, r in roles.items() if r == "legit"}

    cyc, cpu, rss, fm, pin = [], [], [], [], []
    reroutes, errors = [], 0
    first_suspect = first_mitig = None
    fp_suspect_s = fp_mitig = 0
    tp = fp = fn = tn = 0
    legit_fs = exposed_fs = 0
    path_since, lifetimes = {}, []
    path = resolve_jsonl(os.path.join(run_dir, "controller.jsonl"))
    if path is None:
        return {}
    for rec in read_jsonl(path):
        t = rec["t"] - t_start
        typ = rec["type"]
        if typ == "error":
            errors += 1
        elif typ == "flow_new":
            path_since[rec["flow"]] = t
        elif typ == "reroute":
            if lo <= t <= hi:
                reroutes.append(t)
            if rec["flow"] in path_since:
                lifetimes.append(t - path_since[rec["flow"]])
            path_since[rec["flow"]] = t
        elif typ == "mitigation" and rec.get("action") in ("meter", "drop"):
            if rec["src"] in attackers and first_mitig is None and attack_start is not None and t >= attack_start:
                first_mitig = t
            if rec["src"] in legit:
                fp_mitig += 1
        elif typ == "cycle":
            if not lo <= t <= hi:
                continue
            cyc.append(rec.get("cycle_s", 0.0) * 1000)
            cpu.append(rec.get("cpu", 0.0))
            rss.append(rec.get("rss_mb", 0.0))
            st = rec.get("state") or {}
            ctl = st.get("control", {})
            fm.append(ctl.get("flow_mod_rate", 0.0))
            pin.append(ctl.get("packet_in_rate", 0.0))
            attack_on = attack_start is not None and t >= attack_start
            info = rec.get("info", {})
            # B0-B2 log the detector scores in observe-only mode (detector_acts false): they are
            # not that variant's detection, so they stay out of its detection metrics
            scores = (info.get("scores") or {}) if info.get("detector_acts", True) else {}
            for ip, s in scores.items():
                sus = bool(s.get("suspect"))
                if ip in attackers:
                    if sus and attack_on and first_suspect is None:
                        first_suspect = t
                    tp, fn = tp + (sus and attack_on), fn + (not sus and attack_on)
                    fp, tn = fp + (sus and not attack_on), tn + (not sus and not attack_on)
                elif ip in legit:
                    fp_suspect_s += sus
                    fp, tn = fp + sus, tn + (not sus)
            # exposure: legit flows sharing a link with attacker flows this second
            flows = st.get("flows", {})
            bad_links = set()
            for f in flows.values():
                if f.get("src") in attackers and f.get("bps", 0) > 0:
                    bad_links.update(topo.path_links(f.get("path") or []))
            for f in flows.values():
                if f.get("src") in legit:
                    legit_fs += 1
                    exposed_fs += bool(bad_links & set(topo.path_links(f.get("path") or [])))
    for key, since in path_since.items():
        lifetimes.append(max(0.0, hi - since))
    span_min = (hi - lo) / 60.0
    return dict(
        reroutes=len(reroutes), reroutes_per_min=len(reroutes) / span_min if span_min else NAN,
        route_lifetime_s=mean(lifetimes),
        detect_delay_s=(first_suspect - attack_start) if first_suspect is not None else NAN,
        mitigate_delay_s=(first_mitig - attack_start) if first_mitig is not None else NAN,
        fp_suspect_s=fp_suspect_s, fp_mitigations=fp_mitig,
        precision=tp / (tp + fp) if tp + fp else NAN, recall=tp / (tp + fn) if tp + fn else NAN,
        fpr=fp / (fp + tn) if fp + tn else NAN,
        exposure=exposed_fs / legit_fs if legit_fs else NAN,
        cycle_p50_ms=pct(cyc, 0.5), cycle_p95_ms=pct(cyc, 0.95), cpu_mean=mean(cpu),
        rss_max_mb=max(rss) if rss else NAN, flow_mod_rate=mean(fm), packet_in_rate=mean(pin),
        errors=errors, attack=attack_start is not None)


def run_metrics(run_dir):
    meta, cfg, topo, roles, names = load_run(run_dir)
    g_all, g_post = goodput(run_dir, meta, names)
    row = {"topo": meta["topo"], "scenario": meta["scenario"], "variant": meta["variant"],
           "tag": meta.get("tag", ""), "seed": meta["seed"], "n_switches": len(topo.switches),
           "n_links": len(topo.raw_links), "goodput_mbps": g_all, "goodput_post_mbps": g_post}
    row.update(ping_stats(run_dir, meta))
    row.update(controller_metrics(run_dir, meta, cfg, topo, roles))
    row["run_dir"] = run_dir
    return row


def all_runs(results="results"):
    rows = []
    for meta_path in sorted(glob.glob(os.path.join(results, "**", "meta.json"), recursive=True)):
        run_dir = os.path.dirname(meta_path)
        # smoke runs (45 s, same seed-1 keys as the campaign) would pollute the paired tables
        parts = os.path.relpath(run_dir, results).split(os.sep)
        if "smoke" in parts:
            continue
        # pre_freeze runs were made with the code before the parameter freeze: never mixed in
        if any("pre_freeze" in p for p in parts):
            continue
        if not os.path.exists(os.path.join(run_dir, "DONE")):
            continue
        try:
            rows.append(run_metrics(run_dir))
        except Exception as e:   # one broken run must not stop the analysis
            print(f"skip {run_dir}: {e!r}", file=sys.stderr)
    return rows


def write_csv(rows, path):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?", help="one run directory")
    ap.add_argument("--all", metavar="RESULTS", help="every finished run under this folder")
    ap.add_argument("--out", default="figures/runs.csv")
    a = ap.parse_args()
    if a.all:
        rows = all_runs(a.all)
        write_csv(rows, a.out)
        print(f"{len(rows)} runs -> {a.out}")
    elif a.run:
        for k, v in run_metrics(a.run).items():
            print(f"{k:20s} {v}")
    else:
        ap.error("give a run directory or --all results")


if __name__ == "__main__":
    main()
