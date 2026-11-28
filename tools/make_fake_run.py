#!/usr/bin/env python3
"""Build SYNTHETIC finished run folders (owner: M5), so the analysis and the report figures
can be written before the Linux machine sends real results.

    python tools/make_fake_run.py                 # results_fake/t1/S4/{B2,B3,B5}/seed{1,2,3}
    python analysis/report.py --results results_fake --out figures_fake

Each folder looks exactly like what run.py writes: meta.json, config.yaml, controller.jsonl,
iperf_<host>_<port>.json, ping_<host>.txt, DONE. The controller log is the fake T1 attack log
pushed through the real pipeline of the variant (open loop), so scores, reroutes and
mitigation actions are real decisions; goodput and RTT are invented from a simple model.
NEVER put these numbers in the report.
"""
import argparse
import json
import os
import random
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from sdn_mp.config import load_variant, save_config   # noqa: E402
from sdn_mp.logger import JsonlLogger, read_jsonl     # noqa: E402
from sdn_mp.pipeline import Pipeline                  # noqa: E402
from sdn_mp.topo import Topology                      # noqa: E402

WARMUP, DURATION, T0 = 20, 100, 40


def one_run(out, variant, seed, fake_log):
    os.makedirs(out, exist_ok=True)
    cfg = load_variant(variant, {"topology": {"file": "topos/t1.yaml"}})
    save_config(cfg, os.path.join(out, "config.yaml"))
    topo = Topology("topos/t1.yaml")
    pipe = Pipeline(topo, cfg)
    rnd = random.Random(seed * 7 + len(variant))
    log_path = os.path.join(out, "controller.jsonl")
    if os.path.exists(log_path):
        os.remove(log_path)
    log = JsonlLogger(log_path)
    states = [r["state"] for r in read_jsonl(fake_log, "cycle")]
    t_start = states[0]["t"]
    log.write("start", t=t_start - 0.5, variant=variant)
    paths, mitigated = {}, set()
    for st in states:
        t = st["t"]
        for k, f in st["flows"].items():
            if k not in paths:
                paths[k] = f["path"]
                log.write("flow_new", t=t, flow=k, path=f["path"])
            f["path"] = paths[k]
        dec = pipe.step(st)
        for k, new in dec["changes"].items():
            log.write("reroute", t=t, flow=k, old=paths[k], new=new, reason="optimizer")
            paths[k] = new
        for ip, act in dec["mitigation"].items():
            log.write("mitigation", t=t, src=ip, action=act, sw="s1")
            if act in ("meter", "drop"):
                mitigated.add(ip)
        log.write("cycle", t=t, decision=dec["changes"], info={"scores": dec["info"]["scores"]},
                  cycle_s=rnd.uniform(0.002, 0.008) * (3 if "LP" in variant else 1), cpu=rnd.uniform(3, 9),
                  rss_mb=rnd.uniform(80, 90), n_flows=len(st["flows"]), state=st)
    # QoS model (invented): spreading helps, mitigation helps after the attack
    spread = 1.0 if cfg["features"]["reoptimize"] else 0.4
    protect = 1.0 if cfg["features"]["mitigation"] else 0.6
    procs = []
    for i, h in enumerate(["h1", "h2", "h3", "h4", "h1", "h2"]):
        port = 5201 + i
        ivs = []
        for s in range(WARMUP + DURATION):
            base = 2.0 * (0.5 + 0.5 * spread)
            if s >= T0:
                base *= protect
            ivs.append({"sum": {"end": s + 1.0, "bits_per_second": base * 1e6 * rnd.uniform(0.9, 1.05)}})
        json.dump({"start": {"timestamp": {"timesecs": t_start}}, "intervals": ivs},
                  open(os.path.join(out, f"iperf_{h}_{port}.json"), "w"))
        procs.append(port)
    with open(os.path.join(out, "ping_h1.txt"), "w") as f:
        seq = 0
        for k in range(int((WARMUP + DURATION) / 0.2)):
            t = k * 0.2
            seq += 1
            rtt = 11 + (0 if t < T0 else (2 if protect == 1.0 else 25)) + rnd.uniform(0, 3) / spread
            f.write(f"[{t_start + t:.3f}] 64 bytes from 10.0.0.200: icmp_seq={seq} ttl=64 time={rtt:.2f} ms\n")
    events = [{"t_rel": T0, "t": t_start + T0, "label": "attack a1 1000pps"},
              {"t_rel": T0, "t": t_start + T0, "label": "attack a2 1000pps"}]
    json.dump({"scenario": "S4", "variant": variant, "seed": seed, "topo": "t1", "t_start": t_start,
               "warmup_s": WARMUP, "duration_s": DURATION, "event_t0_s": T0, "server_bw": None,
               "events": events, "tag": "", "overrides": []},
              open(os.path.join(out, "meta.json"), "w"), indent=2)
    open(os.path.join(out, "DONE"), "w").close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results_fake")
    ap.add_argument("--variants", nargs="+", default=["B2", "B3", "B5"])
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    a = ap.parse_args()
    fake = os.path.join(REPO, a.out, "_fake_controller.jsonl")
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "make_fake_log.py"), "--out", fake,
                    "--seconds", str(WARMUP + DURATION)], check=True, cwd=REPO, stdout=subprocess.DEVNULL)
    for v in a.variants:
        for s in a.seeds:
            one_run(os.path.join(REPO, a.out, "t1", "S4", v, f"seed{s}"), v, s, fake)
    print(f"{len(a.variants) * len(a.seeds)} fake runs -> {a.out}/t1/S4/")


if __name__ == "__main__":
    main()
