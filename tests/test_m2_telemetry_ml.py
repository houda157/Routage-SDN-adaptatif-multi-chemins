"""M2 tests: src_diversity, B6 feedback, S10/S11, LightGBM pipeline, public-dataset converter."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from sdn_mp import cost, feedback            # noqa: E402
from sdn_mp.config import load_variant       # noqa: E402
from sdn_mp.pipeline import Pipeline         # noqa: E402
from sdn_mp.telemetry import Telemetry       # noqa: E402
from sdn_mp.topo import Topology             # noqa: E402

T1 = Topology("topos/t1.yaml")
T2 = Topology("topos/t2.yaml")
A = ["s1", "s2", "s6"]
LEGIT = ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4"]
SRV = "10.0.0.200"


def test_src_diversity():
    tel = Telemetry(T1, load_variant("B5"))
    meta = {f"k{i}": {"src": "10.0.0.1", "dst": SRV, "dport": 5201 + (i % 2), "path": A} for i in range(4)}
    st = tel.build_state(100.0, meta)
    assert st["sources"]["10.0.0.1"]["src_diversity"] == 2.0



def test_packet_in_counts_across_cycles():
    """build_state swaps new_flows for a fresh counter: packet-ins after a cycle must still count
    (smoke 28/11: the fresh one had no default -> KeyError on every packet-in, no flow routed)."""
    tel = Telemetry(T1, load_variant("B5"))
    for t in (100.0, 101.0):
        tel.on_packet_in("10.0.0.1")
        tel.on_packet_in("10.0.0.1")
        st = tel.build_state(t, {})
        assert st["sources"]["10.0.0.1"]["new_flows_rate"] > 0

def _state(t, fb_records):
    links = {l: dict(v, bps=0.0, util=0.2, loss=0.0, q=1.0, age=0.1) for l, v in T1.links.items()}
    flows = {f"{ip}>{SRV}/1/0/0": {"src": ip, "dst": SRV, "proto": 1, "path": A, "bps": 1e3} for ip in LEGIT}
    return {"t": t, "dt": 1.0, "links": links, "flows": flows, "sources": {}, "control": {},
            "feedback": {f"{r['src']}>{SRV}": r for r in fb_records}}


def _rec(ip, t, rtt, loss=0.0, agent=None):
    return {"t": t, "agent": agent or ip, "src": ip, "dst": SRV, "rtt_p50_ms": rtt, "rtt_p95_ms": rtt,
            "loss": loss, "n": 10}


def _run(cfg, rtt_of, seconds=60):
    mem, last = {}, None
    for t in range(seconds):
        w = (t // 5) * 5                         # one report every 5 s per agent
        st = _state(float(t), [_rec(ip, float(w), rtt_of(ip, t)) for ip in LEGIT])
        last = feedback.apply(st, mem, cfg)
    return last, mem


def test_feedback_raises_uncertainty_when_all_agents_see_hidden_delay():
    cfg = load_variant("B6")
    st, mem = _run(cfg, lambda ip, t: 13.0 + (ip == "10.0.0.1") * 0.3 + (60.0 if t >= 30 else 0.0))
    assert st["links"]["s1-s2"].get("fb_u", 0) > 0.5 and st["links"]["s2-s6"].get("fb_u", 0) > 0.5
    c = cfg["cost"]
    assert cost.link_cost(st["links"]["s1-s2"], c) > cost.link_cost(dict(st["links"]["s1-s2"], fb_u=0.0), c)


def test_one_lying_agent_is_outvoted_and_stale_reports_ignored():
    cfg = load_variant("B6")
    st, mem = _run(cfg, lambda ip, t: 13.0 * (10 if (ip == "10.0.0.1" and t >= 30) else 1))
    assert not mem["fb_u"], "one liar among 4 healthy agents must change nothing"
    old = _state(200.0, [_rec("10.0.0.1", 150.0, 500.0)])
    feedback.apply(old, mem, cfg)
    assert old["feedback"][f"10.0.0.1>{SRV}"]["why"] == "stale"


def test_feedback_never_triggers_mitigation():
    cfg = load_variant("B6")
    pipe = Pipeline(T1, cfg)
    for t in range(60):
        st = _state(float(t), [_rec(ip, float((t // 5) * 5), 13.0 + (500.0 if t > 30 else 0), loss=0.5 if t > 30 else 0)
                               for ip in LEGIT])
        st["sources"] = {ip: {"pkt_rate": 10.0, "byte_rate": 1e4, "n_flows": 1, "new_flows_rate": 0.0,
                              "pkt_per_flow": 10.0, "src_diversity": 1.0} for ip in LEGIT}
        dec = pipe.step(st)
        assert not dec["mitigation"]


def test_endpoint_scenarios():
    from scenarios import SCENARIOS

    class Ctx:
        def __init__(self, topo):
            self.model, self.cfg, self.calls = topo, load_variant("B6"), []
        def iperf(self, h, rate_mbps, **k): self.calls.append(("iperf", h))
        def ping(self, h, **k): self.calls.append(("ping", h))
        def agent(self, h, mode="ok", **k): self.calls.append(("agent", h, mode))
        def at(self, t, label, fn): self.calls.append(("at", label))
        def hosts(self, role): return [n for n, h in self.model.hosts.items() if h["role"] == role]

    for topo in (T1, T2):
        ctx = Ctx(topo)
        SCENARIOS["S10"](ctx)
        assert {c[2] for c in ctx.calls if c[0] == "agent"} == {"lie", "silent"}
        ctx = Ctx(topo)
        SCENARIOS["S11"](ctx)
        assert any(c[0] == "at" and "netem" in c[1] for c in ctx.calls)


def test_lightgbm_train_and_load(tmp_path):
    import csv
    import random
    rnd = random.Random(1)
    data = tmp_path / "local.csv"
    feats = load_variant("B5")["detector"]["features"]
    with open(data, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["topo", "scenario", "variant", "seed", "t_rel", "ip", "role"] + feats + ["n_flows", "label", "warmup"])
        for sc in ("S4", "S5", "S7"):
            for t in range(300):
                att = t % 3 == 0
                pr = rnd.uniform(800, 1200) if att else rnd.uniform(100, 300)
                nf = rnd.uniform(100, 300) if (att and sc == "S5") else rnd.uniform(0, 2)
                w.writerow(["t1", sc, "B5", 1, t, "x", "attacker" if att else "legit", pr, pr * 1000, nf,
                            pr / 3, 1, 3, int(att), 0])
    model = tmp_path / "model.pkl"
    subprocess.run([sys.executable, "ml/train.py", "--data", str(data), "--out", str(model)], check=True,
                   cwd=REPO, stdout=subprocess.DEVNULL)
    assert model.exists() and (tmp_path / "model_card.json").exists()
    from sdn_mp.detector import Detector
    det = Detector(load_variant("B5-LGBM", {"detector": {"lgbm_model": str(model)}}))
    assert det.model is not None
    assert det.model.predict_proba([[1000, 1e6, 0, 333, 1]])[0][1] > 0.5


def test_convert_public(tmp_path):
    src = tmp_path / "insdn.csv"
    src.write_text("Flow ID,Src IP,Src Port,Dst IP,Dst Port,Protocol,Timestamp,Flow Duration,Tot Fwd Pkts,"
                   "Tot Bwd Pkts,TotLen Fwd Pkts,Label\n"
                   "a,10.0.0.9,1,10.0.0.1,80,17,1/1/2020 10:00:00,1000000,1000,0,64000,DDoS\n"
                   "b,10.0.0.5,2,10.0.0.1,443,6,1/1/2020 10:00:00,2000000,200,150,200000,Normal\n")
    out = tmp_path / "f.csv"
    subprocess.run([sys.executable, "ml/convert_public.py", str(src), "--out", str(out)], check=True, cwd=REPO,
                   stdout=subprocess.DEVNULL)
    rows = out.read_text().strip().splitlines()
    assert rows[0].startswith("ip,window,pkt_rate") and len(rows) >= 3
    assert any(r.startswith("10.0.0.9,") and r.endswith(",1") for r in rows)


def _s11_run(cfg, seconds=80):
    """after-run S11 B6 seed1 in miniature: p50 12 ms, p95 noisy (iperf queueing); netem +30 ms
    on s2-s6 from t=40 s (p50 -> 72 ms); in the 2nd fault window the counters show s1-s2 at 85 %."""
    mem, last, noise = {}, None, [60, 148, 57, 69, 72, 140, 63, 100]
    for t in range(seconds):
        w = (t // 5) * 5
        fault = w >= 45
        recs = []
        for i, ip in enumerate(LEGIT):
            r = _rec(ip, float(w), 0.0)
            r["rtt_p50_ms"] = 72.0 + i * 0.3 if fault else 12.2 + i * 0.1
            r["rtt_p95_ms"] = 150.0 if fault else float(noise[(w // 5 + i) % len(noise)])
            recs.append(r)
        st = _state(float(t), recs)
        if w == 50:
            st["links"]["s1-s2"]["util"] = 0.85
        last = feedback.apply(st, mem, cfg)
        if w == 50 and t == 50:
            assert all(r["why"] == "counters explain" for r in st["feedback"].values())
    return last, mem


def test_feedback_uses_p50_and_counters_explain_holds_the_streak():
    cfg = load_variant("B6")
    assert cfg["feedback"]["rtt_stat"] == "p50"
    st, mem = _s11_run(cfg)
    assert st["links"]["s2-s6"].get("fb_u", 0) > 0, "the S11 fault must raise fb_u on s2-s6"
    # the window explained by the counters did not reset the streak and was not learned as normal
    assert all(max(h) < 5.0 for h in mem["fb_hist"].values())


def test_feedback_p95_rtt_stat_still_available():
    cfg = load_variant("B6")
    cfg["feedback"]["rtt_stat"] = "p95"
    st = _state(10.0, [_rec("10.0.0.1", 10.0, 13.0)])
    st["feedback"][f"10.0.0.1>{SRV}"]["rtt_p95_ms"] = 99.0
    feedback.apply(st, {}, cfg)
    assert st["feedback"][f"10.0.0.1>{SRV}"]["residual_ms"] == 99.0 - st["feedback"][f"10.0.0.1>{SRV}"]["predicted_ms"]


def test_first_window_explained_by_counters_does_not_crash():
    """fixes-after-run re-run: when the FIRST window of a pair was "counters explain", its streak
    was never set and the next read raised KeyError: the whole cycle failed (1-12 per B6 run)."""
    cfg = load_variant("B6")
    mem = {}
    st = _state(10.0, [_rec(ip, 10.0, 13.0) for ip in LEGIT])
    st["links"]["s1-s2"]["util"] = 0.85                        # counters explain the first window
    feedback.apply(st, mem, cfg)
    assert all(r["why"] == "counters explain" for r in st["feedback"].values())
    assert all(p not in mem["fb_streak"] for p in st["feedback"])
    for t in range(11, 40):                                    # then healthy, then degraded windows
        w = (t // 5) * 5
        st = _state(float(t), [_rec(ip, float(w), 13.0 + (60.0 if w >= 30 else 0.0)) for ip in LEGIT])
        feedback.apply(st, mem, cfg)                           # must not raise KeyError
    assert all(mem["fb_streak"][p] >= cfg["feedback"]["confirm_windows"] for p in st["feedback"])
    assert st["links"]["s2-s6"].get("fb_u", 0) > 0
