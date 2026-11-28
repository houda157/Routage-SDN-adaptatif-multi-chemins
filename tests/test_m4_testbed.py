"""M4 tests: fat-tree topologies, S3/S9/S12, every scenario on every topology."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import paths                    # noqa: E402
from sdn_mp.config import load_variant      # noqa: E402
from sdn_mp.topo import Topology            # noqa: E402

TOPOS = ["topos/t1.yaml", "topos/t2.yaml", "topos/t3.yaml", "topos/t3k6.yaml"]


class Ctx:
    def __init__(self, topo):
        self.model, self.cfg, self.calls = topo, load_variant("B5"), []
    def iperf(self, h, rate_mbps, **k): self.calls.append(("iperf", h, rate_mbps, k))
    def ping(self, h, **k): self.calls.append(("ping", h))
    def attack(self, h, **k): self.calls.append(("attack", h))
    def agent(self, h, **k): self.calls.append(("agent", h))
    def at(self, t, label, fn): self.calls.append(("at", label))
    def dst_of(self, h): return self.model.hosts[h].get("dst", "srv")
    def hosts(self, role): return [n for n, h in self.model.hosts.items() if h["role"] == role]


@pytest.mark.parametrize("path", TOPOS)
def test_topology_is_consistent(path):
    t = Topology(path)
    used = set()
    for l in t.raw_links:
        for sw, port in ((l["a"], l["a_port"]), (l["b"], l["b_port"])):
            assert (sw, port) not in used
            used.add((sw, port))
            assert len(f"{sw}-eth{port}") <= 15, "Linux interface names are limited to 15 chars"
    for name, h in t.hosts.items():
        assert (h["switch"], h["port"]) not in used
        used.add((h["switch"], h["port"]))
    assert len({h["ip"] for h in t.hosts.values()}) == len(t.hosts)
    assert len({s["dpid"] for s in t.switches.values()}) == len(t.switches)
    g = t.graph()
    for name, h in t.hosts.items():
        if h["role"] in ("legit", "attacker"):
            dst = t.hosts[h.get("dst", "srv")]
            assert dst["role"] == "server" and paths.k_paths(g, h["switch"], dst["switch"], 3)
    for spec in t.traffic.values():
        for f in spec["flows"]:
            assert t.hosts[f["host"]]["role"] == "legit"
        if "fail_link" in spec:
            u, v = spec["fail_link"]
            assert f"{u}-{v}" in t.links


@pytest.mark.parametrize("path", TOPOS)
def test_every_scenario_runs_on_every_topology(path):
    from scenarios import SCENARIOS
    topo = Topology(path)
    for name, fn in SCENARIOS.items():
        ctx = Ctx(topo)
        try:
            fn(ctx)
        except NotImplementedError:
            continue                          # scenario lives on another member's branch
        assert any(c[0] == "iperf" for c in ctx.calls), name
        for c in ctx.calls:
            if c[0] in ("iperf", "ping", "attack", "agent"):
                assert c[1] in topo.hosts, f"{name} on {path}: unknown host {c[1]}"


def test_s9_exceeds_capacity_and_s3_adds_new_legit_flows():
    from scenarios import SCENARIOS
    t1 = Topology("topos/t1.yaml")
    ctx = Ctx(t1)
    SCENARIOS["S9"](ctx)
    assert sum(c[2] for c in ctx.calls if c[0] == "iperf") > 38           # A+B+C = 38 Mbit/s
    ctx = Ctx(t1)
    SCENARIOS["S3"](ctx)
    late = [c for c in ctx.calls if c[0] == "iperf" and c[3].get("start", 0) >= 40]
    assert len(late) == 16 and not [c for c in ctx.calls if c[0] == "attack"]
