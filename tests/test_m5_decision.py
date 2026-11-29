"""M5 tests: LP optimizer (B2-LP ablation)."""
import json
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


def test_iperf_json_with_junk_lines_is_parsed(tmp_path):
    from analysis import metrics
    good = {"start": {"timestamp": {"timesecs": 100}}, "intervals": [{"sum": {"end": 1.0, "bits_per_second": 2e6}}]}
    p = tmp_path / "iperf_h1_5201.json"
    p.write_text("iperf_json_finish: pthread_mutex_lock: Success\n" + json.dumps(good, indent=1)
                 + "\niperf_errexit: pthread_mutex_unlock: Invalid argument\n")
    assert metrics.read_iperf_json(str(p)) == good
    bad = tmp_path / "iperf_h2_5202.json"
    bad.write_text("iperf3: error - unable to connect\n")
    assert metrics.read_iperf_json(str(bad)) is None
    cut = tmp_path / "iperf_h3_5203.json"
    cut.write_text('{"start": {"timestamp"')
    assert metrics.read_iperf_json(str(cut)) is None


def test_all_runs_skips_smoke_and_pre_freeze(tmp_path):
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for sub in ("res", "res/smoke", "res/t1_pre_freeze"):
        subprocess.run([sys.executable, "tools/make_fake_run.py", "--out", str(tmp_path / sub), "--variants", "B3",
                        "--seeds", "1"], check=True, cwd=root, stdout=subprocess.DEVNULL)
    from analysis import metrics
    rows = metrics.all_runs(str(tmp_path / "res"))
    assert len(rows) == 1
    rel = os.path.relpath(rows[0]["run_dir"], str(tmp_path / "res"))
    assert "smoke" not in rel and "pre_freeze" not in rel


def test_phi3_does_not_overflow_on_a_huge_utilisation():
    """after-run S3: OverflowError('math range error') from phi3 failed 5 whole cycles."""
    import math
    from sdn_mp import cost
    c = load_variant("B5")["cost"]
    assert c["phi"] == "phi3"
    v = cost.phi(1e6, c)
    assert math.isfinite(v) and v == math.exp(50.0) - 1.0
    assert cost.phi(0.95, c) == math.exp(c["phi3_k"] * (0.95 - c["phi3_u0"])) - 1.0   # unchanged below the clamp
    link = {"util": 1e6, "delay_ms": 2.5, "loss": 0.0, "q": 1.0}
    assert math.isfinite(cost.link_cost(link, c))


def test_guard_blocks_return_to_the_path_just_left():
    """after-run S1 B6: flows bounced s1-s2-s6 <-> s1-s3-s6 every ~10 s (right after hold_time)."""
    from sdn_mp import guard
    cfg = load_variant("B4")
    assert cfg["guard"]["min_return_s"] == 30
    flows = {"f": {"bps": 5e6, "path": B}}
    costs = {l: 1.0 for l in T1.links}
    costs["s1-s3"] = costs["s3-s6"] = 10.0                 # B is now expensive, A looks better
    mem = {"last_move": {"f": 100.0}, "prev_path": {"f": list(A)}}  # f left A for B at t=100
    assert guard.filter_moves({"f": A}, flows, costs, 115.0, mem, cfg) == {}         # back to A: blocked
    assert guard.filter_moves({"f": C}, flows, costs, 115.0, mem, cfg) == {"f": C}   # another path: ok
    assert guard.filter_moves({"f": A}, flows, costs, 131.0, mem, cfg) == {"f": A}   # after 30 s: ok
    cfg["features"]["guard"] = False                        # B2/B3: no guard, no rule
    assert guard.filter_moves({"f": A}, flows, costs, 115.0, mem, cfg) == {"f": A}


def test_pipeline_records_the_path_a_flow_left():
    from sdn_mp.pipeline import Pipeline
    cfg = load_variant("B4")
    pipe = Pipeline(T1, cfg)
    links = _links(T1)
    flows = {f"10.0.0.{1 + i % 4}>10.0.0.200/6/{40000 + i}/5201": {"src": f"10.0.0.{1 + i % 4}", "dst": "10.0.0.200",
                                                                    "path": list(A), "bps": 2.6e6} for i in range(6)}
    for l in T1.path_links(A):
        links[l].update(util=0.95, bps=0.95 * links[l]["cap_mbps"] * 1e6)
    dec = pipe.step({"t": 100.0, "dt": 1.0, "links": links, "flows": flows, "sources": {}, "control": {}, "feedback": {}})
    assert dec["changes"], "load on A must move some flows"
    for key in dec["changes"]:
        assert pipe.mem["prev_path"][key] == A and pipe.mem["last_move"][key] == 100.0
