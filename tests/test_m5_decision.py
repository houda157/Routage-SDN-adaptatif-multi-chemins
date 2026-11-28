"""M5 tests: LP optimizer (B2-LP ablation)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sdn_mp import optimizer, paths            # noqa: E402
from sdn_mp.config import load_variant         # noqa: E402
from sdn_mp.topo import Topology               # noqa: E402

T1 = Topology("topos/t1.yaml")
T2 = Topology("topos/t2.yaml")
A, B, C = ["s1", "s2", "s6"], ["s1", "s3", "s6"], ["s1", "s4", "s5", "s6"]


def _links(topo):
    return {l: dict(v, bps=0.0, util=0.0, loss=0.0, q=1.0, age=0.1) for l, v in topo.links.items()}


def _max_util(topo, assign, flows):
    load = {}
    for k, p in assign.items():
        for l in topo.path_links(p):
            load[l] = load.get(l, 0.0) + flows[k]["bps"]
    return max(v / (topo.links[l]["cap_mbps"] * 1e6) for l, v in load.items())


def test_lp_spreads_t1_like_greedy_or_better():
    cfg = load_variant("B2-LP")
    flows = {f"f{i}": {"src": "10.0.0.1", "bps": 2.6e6, "path": A} for i in range(10)}
    cands = {k: [A, B, C] for k in flows}
    lp = optimizer.lp(flows, cands, _links(T1), {}, cfg)
    gr = optimizer.greedy(flows, cands, _links(T1), {}, cfg)
    assert set(lp) == set(flows)
    assert len({tuple(p) for p in lp.values()}) == 3
    assert _max_util(T1, lp, flows) <= _max_util(T1, gr, flows) + 1e-9


def test_lp_on_t2_s2_is_feasible_and_fast():
    cfg = load_variant("B2-LP", {"topology": {"file": "topos/t2.yaml"}})
    g = T2.graph()
    flows = {}
    for f in T2.traffic["S2"]["flows"]:
        h = T2.hosts[f["host"]]
        p = paths.shortest_by_delay(g, h["switch"], T2.hosts[h["dst"]]["switch"])
        for i in range(f["n"]):
            flows[f"{f['host']}-{i}"] = {"src": h["ip"], "bps": f["rate_mbps"] * 1e6, "path": p}
    cands = {k: paths.k_paths(g, f["path"][0], f["path"][-1], 3) for k, f in flows.items()}
    t = time.perf_counter()
    plan = optimizer.lp(flows, cands, _links(T2), {}, cfg)
    assert time.perf_counter() - t < 2.0
    assert _max_util(T2, plan, flows) <= 1.0


def test_lp_never_crashes_when_demand_does_not_fit():
    cfg = load_variant("B2-LP")
    flows = {f"f{i}": {"src": "10.0.0.1", "bps": 10e6, "path": A} for i in range(8)}   # 80 > 38
    plan = optimizer.lp(flows, {k: [A, B, C] for k in flows}, _links(T1), {}, cfg)
    assert set(plan) == set(flows)


def test_assign_uses_lp_then_cache():
    cfg = load_variant("B2-LP")
    optimizer._LP.update(cycle=0, last={})
    flows = {f"f{i}": {"src": "10.0.0.1", "bps": 2.6e6, "path": A} for i in range(4)}
    cands = {k: [A, B, C] for k in flows}
    kinds = [optimizer.assign(flows, cands, _links(T1), {}, cfg)[1] for _ in range(6)]
    assert kinds[0] == "lp" and kinds[1] == "lp(cached)" and kinds[5] == "lp"


def test_metrics_and_report_on_fake_runs(tmp_path):
    import subprocess
    out = tmp_path / "res"
    subprocess.run([sys.executable, "tools/make_fake_run.py", "--out", str(out), "--variants", "B3", "B5",
                    "--seeds", "1", "2"], check=True, cwd=os.path.dirname(os.path.dirname(__file__)),
                   stdout=subprocess.DEVNULL)
    from analysis import metrics, report
    rows = metrics.all_runs(str(out))
    assert len(rows) == 4
    b5 = [r for r in rows if r["variant"] == "B5"][0]
    assert 0 < b5["detect_delay_s"] < 5 and b5["mitigate_delay_s"] >= b5["detect_delay_s"]
    assert b5["fp_mitigations"] == 0 and b5["recall"] > 0.9
    assert b5["rtt_p95_ms"] > b5["rtt_p50_ms"] > 0
    md = report.hypotheses(rows)
    assert "H5" in md and "t1 S4" in md


def test_parse_sets():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run", os.path.join(os.path.dirname(os.path.dirname(__file__)), "run.py"))
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    assert run.parse_sets(["guard.hysteresis_rel=0.3", "cost.phi=phi2"]) == \
        {"guard": {"hysteresis_rel": 0.3}, "cost": {"phi": "phi2"}}
