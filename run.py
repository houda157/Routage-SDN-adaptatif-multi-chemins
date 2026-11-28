#!/usr/bin/env python3
"""Run ONE experiment (owner: M4). Linux + root only.

    sudo ./venv/bin/python run.py --scenario S2 --variant B2 --seed 1

What it does:
  1. cleans Mininet (mn -c), creates results/<topo>/<scenario>/<variant>/seed<seed>/
  2. writes the merged config there and starts the controller (sdn_mp.launch) with it
  3. builds the Mininet topology, waits for all switches to connect, sets static ARP
  4. runs the scenario: traffic, attacks, events, for warmup_s + duration_s
  5. stops everything, writes meta.json and a DONE flag (finished runs are skipped)

Outputs per run: controller.jsonl, controller.out, iperf_<host>_<port>.json, feedback/<host>.jsonl,
                 ping_<host>.txt, meta.json, config.yaml
"""
import argparse
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

from sdn_mp.config import deep_merge, load_variant, save_config  # noqa: E402


def parse_sets(items):
    """["guard.hysteresis_rel=0.3", "cost.phi=phi2"] -> nested dict (values parsed as YAML)."""
    import yaml
    out = {}
    for item in items:
        key, _, val = item.partition("=")
        if not key or not _:
            raise SystemExit(f"--set needs KEY=VALUE, got {item!r}")
        d = out
        parts = key.split(".")
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = yaml.safe_load(val)
    return out


class ScenarioContext:
    """What a scenario can do. Times are seconds from traffic start."""

    def __init__(self, net, model, cfg, outdir, rng):
        self.net, self.model, self.cfg, self.outdir, self.rng = net, model, cfg, outdir, rng
        self.exp = cfg["experiment"]
        self.total = self.exp["warmup_s"] + self.exp["duration_s"]
        self.procs, self.events, self.files = [], [], []
        self.agents = {}
        self.next_port = 5201

    def dst_of(self, host):
        """Server a host talks to: its 'dst' in the topology YAML, else 'srv' (T1)."""
        return self.model.hosts[host].get("dst", "srv")

    def hosts(self, role):
        return [n for n, h in self.model.hosts.items() if h["role"] == role]

    def _open(self, name):
        f = open(os.path.join(self.outdir, name), "w")
        self.files.append(f)
        return f

    def at(self, t, label, fn):
        self.events.append((t, label, fn))

    def iperf(self, host, rate_mbps, udp=False, start=0.0, duration=None, dst=None):
        """One iperf3 flow host -> its server, with its own server port (iperf3 = 1 client per port)."""
        dst = dst or self.dst_of(host)
        dst_ip = self.model.hosts[dst]["ip"]
        port = self.next_port
        self.next_port += 1
        self.procs.append(self.net.get(dst).popen(["iperf3", "-s", "-1", "-p", str(port)]))
        jitter = self.rng.uniform(0, 2.0)
        dur = int(duration or (self.total - start - jitter - 1))
        rate = rate_mbps * self.rng.uniform(0.95, 1.05)
        cmd = ["iperf3", "-c", dst_ip, "-p", str(port), "-t", str(dur), "-i", "1",
               "-b", f"{rate:.2f}M", "-J"] + (["-u"] if udp else [])
        out = self._open(f"iperf_{host}_{port}.json")

        def _go():
            self.procs.append(self.net.get(host).popen(cmd, stdout=out, stderr=subprocess.STDOUT))
        self.at(start + jitter, f"iperf {host}:{port} {rate:.1f}M", _go)

    def ping(self, host, interval=0.2, dst=None):
        dst_ip = self.model.hosts[dst or self.dst_of(host)]["ip"]
        out = self._open(f"ping_{host}.txt")
        cmd = ["ping", "-D", "-i", str(interval), "-w", str(int(self.total) - 1), dst_ip]
        self.at(0.5, f"ping {host}", lambda: self.procs.append(
            self.net.get(host).popen(cmd, stdout=out, stderr=subprocess.STDOUT)))

    def attack(self, host, start, pps=1000, size=1000, keep_port=True, duration=None, dport=80, dst=None):
        """UDP flood with hping3 (inside Mininet only), towards the attacker's dst server."""
        dst_ip = self.model.hosts[dst or self.dst_of(host)]["ip"]
        dur = int(duration or (self.total - start))
        cmd = ["timeout", str(dur), "hping3", "--udp", "-p", str(dport), "-d", str(size),
               "-i", f"u{int(1e6 / pps)}", "-q"]
        if keep_port:
            cmd += ["-k", "-s", "40000"]
        cmd.append(dst_ip)
        self.at(start, f"attack {host} {pps}pps", lambda: self.procs.append(
            self.net.get(host).popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))

    def agent(self, host, mode="ok", fault_start=0.0, fault_duration=1e9):
        """End-to-end probe agent (B6 feedback) inside a host, see tools/probe_agent.py.
        Started for EVERY variant, so all variants carry the same probe traffic."""
        if host in self.agents:
            return
        fb = self.cfg["feedback"]
        h = self.model.hosts[host]
        cmd = [sys.executable, os.path.join(REPO, "tools", "probe_agent.py"), "--host", host,
               "--src", h["ip"], "--dst", self.model.hosts[self.dst_of(host)]["ip"],
               "--dir", os.path.join(self.outdir, "feedback"), "--interval", str(fb["probe_interval_s"]),
               "--window", str(fb["window_s"]), "--mode", mode, "--fault-start", str(fault_start),
               "--fault-duration", str(fault_duration), "--duration", str(self.total)]
        self.agents[host] = mode
        self.at(0.2, f"agent {host} {mode}", lambda: self.procs.append(
            self.net.get(host).popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))

    def run_clock(self, log):
        t_start = time.time()
        for t, label, fn in sorted(self.events, key=lambda e: e[0]):
            wait = t_start + t - time.time()
            if wait > 0:
                time.sleep(wait)
            fn()
            log.append({"t_rel": t, "t": time.time(), "label": label})
        rest = t_start + self.total + 3 - time.time()
        if rest > 0:
            time.sleep(rest)
        return t_start

    def stop(self):
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
        time.sleep(2)
        for p in self.procs:
            if p.poll() is None:
                p.kill()
        for f in self.files:
            f.close()


def wait_switches(n, timeout=30):
    t_end = time.time() + timeout
    while time.time() < t_end:
        out = subprocess.run(["ovs-vsctl", "--columns=is_connected", "list", "controller"],
                             capture_output=True, text=True).stdout
        if out.count("true") >= n:
            return True
        time.sleep(1)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--topo", default="topos/t1.yaml")
    ap.add_argument("--out", default="results")
    ap.add_argument("--server-bw", type=float, default=None, help="shared bottleneck (H5)")
    ap.add_argument("--duration", type=float, default=None, help="override measurement duration")
    ap.add_argument("--force", action="store_true", help="rerun even if DONE exists")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override one constant, e.g. --set guard.hysteresis_rel=0.3 (repeatable)")
    ap.add_argument("--tag", default="", help="name of this override set; results go to <variant>@<tag>")
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("run with sudo")

    from mininet.log import setLogLevel
    from scenarios import SCENARIOS
    from topos.build import build_net

    extra = {"topology": {"file": a.topo}}
    if a.duration:
        extra["experiment"] = {"duration_s": a.duration}
    overrides = parse_sets(a.set)
    cfg = load_variant(a.variant, deep_merge(extra, overrides))
    topo_name = os.path.splitext(os.path.basename(a.topo))[0]
    vdir = f"{a.variant}@{a.tag}" if a.tag else a.variant
    outdir = os.path.join(REPO, a.out, topo_name, a.scenario, vdir, f"seed{a.seed}")
    if os.path.exists(os.path.join(outdir, "DONE")) and not a.force:
        print(f"skip (done): {outdir}")
        return
    shutil.rmtree(outdir, ignore_errors=True)
    os.makedirs(outdir)
    cfg_path = os.path.join(outdir, "config.yaml")
    save_config(cfg, cfg_path)

    subprocess.run(["mn", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env = dict(os.environ, SDN_CONFIG=cfg_path, SDN_LOG=os.path.join(outdir, "controller.jsonl"),
               SDN_FEEDBACK_DIR=os.path.join(outdir, "feedback"), PYTHONPATH=REPO)
    env.pop("SDN_VARIANT", None)
    ctl_out = open(os.path.join(outdir, "controller.out"), "w")
    ctl = subprocess.Popen([sys.executable, "-m", "sdn_mp.launch", "--config", cfg_path,
                            "--log", os.path.join(outdir, "controller.jsonl"), "--port", "6653"],
                           cwd=REPO, env=env, stdout=ctl_out, stderr=subprocess.STDOUT)
    time.sleep(3)

    setLogLevel("warning")
    net, model = build_net(a.topo, server_bw=a.server_bw)
    events, ctx, ok = [], None, False
    try:
        net.start()
        net.staticArp()
        if not wait_switches(len(model.switches)):
            raise RuntimeError("switches did not connect to the controller")
        rng = random.Random(a.seed)
        ctx = ScenarioContext(net, model, cfg, outdir, rng)
        SCENARIOS[a.scenario](ctx)
        for h in ctx.hosts("legit"):          # probe agents (B6) on every legit host, all variants
            ctx.agent(h)
        print(f"running {a.scenario} / {a.variant} / seed {a.seed} for {ctx.total:.0f}s ...")
        t_start = ctx.run_clock(events)
        ok = True
    finally:
        if ctx:
            ctx.stop()
        net.stop()
        ctl.send_signal(signal.SIGINT)
        try:
            ctl.wait(5)
        except subprocess.TimeoutExpired:
            ctl.kill()
        ctl_out.close()
        subprocess.run(["mn", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    exp = cfg["experiment"]
    meta = {"scenario": a.scenario, "variant": a.variant, "seed": a.seed, "topo": topo_name,
            "t_start": t_start, "warmup_s": exp["warmup_s"], "duration_s": exp["duration_s"],
            "event_t0_s": exp["event_t0_s"], "server_bw": a.server_bw, "events": events,
            "tag": a.tag, "overrides": a.set}
    with open(os.path.join(outdir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    if ok:
        open(os.path.join(outdir, "DONE"), "w").close()
        print(f"done: {outdir}")


if __name__ == "__main__":
    main()
