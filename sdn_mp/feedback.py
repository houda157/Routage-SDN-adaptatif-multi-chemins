"""End-to-end feedback (owner: M2) - variant B6, study sections 7, 21 and 26.

Agents (tools/probe_agent.py, one per legit host) append RTT/loss windows to
$SDN_FEEDBACK_DIR/<host>.jsonl. Each cycle, apply():
  1. reads the new lines (only if the controller has a feedback dir; in replay, the
     recorded state["feedback"] is used instead),
  2. drops what is stale (older than agent_timeout_s) or implausible (RTT below what the
     link delays allow, above max_rtt_ms, loss outside [0, 1]),
  3. compares the observed RTT (feedback.rtt_stat: p50 by default, p95 kept as an option)
     with the RTT the controller PREDICTS for that pair's current path:
     2 x sum of link delays + host links + the queueing delay the counters imply on every
     link of the path, both directions (queue_delay_ms: u/(1-u) x packet transmission time,
     u clipped at queue_u_max, capped at the buffer drain time): residual = observed - predicted,
  4. robust z-score of the residual against the pair's own history (median / MAD),
  5. a pair is BAD after confirm_windows windows with z > mad_z_threshold while the counters
     do NOT already explain it (every link of the path under counter_util_max); it is HEALTHY
     when its last judged window was fine,
  6. per-link attribution: a link is degraded only if it is on the path of at least
     min_agreeing_agents BAD pairs (absolute: a single agent never flips a link), they are a
     majority of the fresh agents crossing it, and NO healthy pair crosses it (a link a healthy
     pair uses is exonerated). One lying agent among healthy ones changes nothing (scenario
     S10). Then it raises the uncertainty term of that link: link["fb_u"] in [0, 1], used by
     cost.link_cost as U_e = max(1 - q_e, fb_u). It decays when the link is no longer blamed.
Feedback NEVER touches the detector score or mitigation (section 7: agents can be noisy,
compromised or wrong). Output in state["feedback"] (logged with the state, so replay works).
"""
import json
import os
import statistics

from .topo import link_id


class Reader:
    """Tails every <agent>.jsonl in a directory, returns the latest record per agent."""

    def __init__(self, directory):
        self.dir = directory
        self.pos = {}
        self.latest = {}

    def poll(self):
        if not self.dir or not os.path.isdir(self.dir):
            return self.latest
        for name in os.listdir(self.dir):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(self.dir, name)
            try:
                with open(path, encoding="utf-8") as f:
                    f.seek(self.pos.get(path, 0))
                    for line in f:
                        if line.endswith("\n"):
                            try:
                                rec = json.loads(line)
                                self.latest[rec["agent"]] = rec
                            except (json.JSONDecodeError, KeyError):
                                pass
                    self.pos[path] = f.tell()
            except OSError:
                continue
        return self.latest


def _path_of(state, src, dst):
    """Path the controller currently uses from src to dst (any flow of that pair, ICMP first)."""
    best = None
    for fl in state["flows"].values():
        if fl.get("src") == src and fl.get("dst") == dst and fl.get("path"):
            if fl.get("proto") == 1:
                return fl["path"]
            best = best or fl["path"]
    return best


def _plinks(p):
    return [link_id(p[i], p[i + 1]) for i in range(len(p) - 1)]


def queue_delay_ms(cap_mbps, util, fb):
    """Mean queueing delay the counters imply on one directed link (M/M/1 waiting time):
    u / (1 - u) x the transmission time of one packet, u clipped below queue_u_max, capped at
    the time to drain a full buffer (queue_buffer_pkts packets, max_queue_size in Mininet)."""
    cap = float(cap_mbps or 0.0)
    if cap <= 0:
        return 0.0
    tx_ms = fb.get("queue_pkt_bytes", 1500) * 8 / (cap * 1e6) * 1000.0
    u = min(max(float(util or 0.0), 0.0), fb.get("queue_u_max", 0.99))
    return min(u / (1.0 - u) * tx_ms, fb.get("queue_buffer_pkts", 100) * tx_ms)


def _record_util(state, mem, fb):
    """Keep each link's utilisation over the last report window: an agent's RTT p50 covers
    window_s seconds, the counters of the current cycle only the last one (after-run S1 B4:
    p50 125 ms in a window at u 0.8-0.86 while the cycle that read it saw u 0.47)."""
    hist = mem.setdefault("fb_util", {})
    keep = fb.get("window_s", 5) + fb["agent_timeout_s"]
    for lid, l in state["links"].items():
        h = hist.setdefault(lid, [])
        h.append((state["t"], float(l.get("util") or 0.0)))
        while h and h[0][0] < state["t"] - keep:
            h.pop(0)


def window_util(state, mem, fb, lid, t_end):
    """Highest utilisation of link lid seen during the report window ending at t_end (plus the
    cycle that follows it), or the current one when nothing was recorded in that window."""
    t_start = t_end - fb.get("window_s", 5)
    vals = [u for t, u in mem.get("fb_util", {}).get(lid, []) if t_start < t <= t_end + state.get("dt", 1.0)]
    return max(vals) if vals else float(state["links"][lid].get("util") or 0.0)


def path_queue_ms(state, mem, fb, links, t_end):
    """Queueing over the probe's round trip: forward links and their reverse direction."""
    total = 0.0
    for l in links:
        u, v = l.split("-", 1)
        for lid in (l, link_id(v, u)):
            if lid in state["links"]:
                total += queue_delay_ms(state["links"][lid].get("cap_mbps"),
                                        window_util(state, mem, fb, lid, t_end), fb)
    return total


def apply(state, mem, cfg, scores=None):
    fb = dict(cfg["feedback"])
    legacy = bool(fb.get("legacy_logic", False))
    learned = (not legacy) and fb.get("predictor", "analytic") == "learned"
    # S4 guard: during a confirmed attack the RTT inflation is attack congestion, not a
    # link fault; feedback observes only (like the counter gate) so it never blames a link.
    attack_active = bool(scores) and any(s.get("confirmed") for s in scores.values())
    if "fb_reader" not in mem:
        mem["fb_reader"] = Reader(os.environ.get("SDN_FEEDBACK_DIR"))
        mem["fb_hist"] = {}       # pair -> list of residuals
        mem["fb_streak"] = {}     # pair -> consecutive degraded windows
        mem["fb_u"] = {}          # link -> uncertainty raised by feedback
        mem["fb_seen"] = {}       # pair -> t of the last record used
        mem["fb_last"] = {}       # pair -> "ok" | "bad" | "counters": its last judged window
        mem["fb_model"] = None
    if learned:
        if mem.get("fb_model") is None:
            try:
                from .learned_rtt import load_model
                mem["fb_model"] = load_model(fb.get("learned_model", "models/learned_rtt.joblib"))
            except Exception as exc:  # surfaced in controller.out, never silent
                print(f"[feedback] learned model unavailable ({exc!r}); using analytic")
                mem["fb_model"] = None
        if mem["fb_model"] is None:
            learned = False
        else:
            fb["confirm_windows"] = fb.get("learned_confirm_windows", 3)
            fb["mad_z_threshold"] = fb.get("learned_z", 3.0)
    now = state["t"]
    _record_util(state, mem, fb)
    if not state.get("feedback"):
        recs = mem["fb_reader"].poll()
        state["feedback"] = {f"{r['src']}>{r['dst']}": dict(r) for r in recs.values()}

    host_ms = 4 * cfg.get("experiment", {}).get("host_link_delay_ms", 0.5)
    on_link, bad_on_link = {}, {}       # link -> set of fresh agents / of agents saying "degraded"
    healthy_links = set()               # links crossed by a pair whose last judged window was fine
    for pair, r in state["feedback"].items():
        r["age"] = now - r.get("t", 0.0)
        r["used"] = False
        if r["age"] > fb["agent_timeout_s"]:
            r["why"] = "stale"
            continue
        src, dst = pair.split(">")
        path = _path_of(state, src, dst)
        # p50, not p95: iperf queueing inflates p95 (after-run S11: residual 48-137 ms of noise
        # before the fault) while the median jumped 12 -> 80 ms on the +30 ms netem fault.
        # legacy_logic reproduces the old p95/static-predictor behaviour for A/B runs.
        if legacy:
            rtt = r.get("rtt_p95_ms")
        else:
            rtt = r.get(f"rtt_{fb.get('rtt_stat', 'p50')}_ms")
            if rtt is None:
                rtt = r.get("rtt_p95_ms")
        loss = r.get("loss")
        if not path or len(path) < 2 or rtt is None:
            r["why"] = "no path or no RTT"
            continue
        links = _plinks(path)
        if any(l not in state["links"] for l in links):
            r["why"] = "unknown link"
            continue
        t_rep = r.get("t", now)
        base_ms = 2 * sum(state["links"][l]["delay_ms"] for l in links) + host_ms
        if legacy:
            queue_ms = 0.0
            predicted = base_ms
        elif learned:
            dlinks = []
            for l in links:
                u_, v_ = l.split("-", 1)
                dlinks += [l, link_id(v_, u_)]
            utils, bps = [], []
            for lid in dlinks:
                lk = state["links"].get(lid)
                if lk is None:
                    continue
                utils.append(window_util(state, mem, fb, lid, t_rep))
                bps.append(float(lk.get("bps") or 0.0) / 1e6)
            from .learned_rtt import feature_vector
            feats = feature_vector(utils, bps, len(links),
                                   float(r.get("rtt_p95_ms", rtt) or rtt) - rtt, loss)
            predicted = float(mem["fb_model"].predict([feats])[0])
            queue_ms = predicted - base_ms
        else:
            queue_ms = path_queue_ms(state, mem, fb, links, t_rep)
            predicted = base_ms + queue_ms
        if rtt < fb["min_rtt_ratio"] * predicted or rtt > fb["max_rtt_ms"] or not 0.0 <= (loss or 0.0) <= 1.0:
            r["why"] = "implausible"
            continue
        if mem["fb_seen"].get(pair) == r.get("t"):
            r["why"] = "already used"
            r["used"] = True
            _tally(pair, links, mem, fb, on_link, bad_on_link, healthy_links)
            continue
        mem["fb_seen"][pair] = r.get("t")
        res = rtt - predicted
        hist = mem["fb_hist"].setdefault(pair, [])
        z = 0.0
        if len(hist) >= fb["min_history"]:
            med = statistics.median(hist)
            mad = statistics.median([abs(h - med) for h in hist])
            z = (res - med) / (1.4826 * mad + fb["mad_floor_ms"])
        if legacy:
            counters_explain = max(state["links"][l]["util"] for l in links) >= fb["counter_util_max"]
        else:
            counters_explain = ((not learned and max(
                window_util(state, mem, fb, l, t_rep) for l in links) >= fb["counter_util_max"])
                or (learned and attack_active))
        if counters_explain:
            # congestion in the counters explains the RTT: this window neither confirms nor
            # clears (streak and history unchanged). Resetting the streak here broke the
            # 2-window confirmation of a real fault (after-run S11 B6: max streak 1).
            bad = False
            why = "counters explain"
            if legacy:
                mem["fb_streak"][pair] = 0
            mem["fb_last"][pair] = "counters"
        else:
            if learned:
                bad = ((z > fb["mad_z_threshold"] and res >= fb.get("learned_floor_ms", 20.0))
                       or (loss or 0.0) > fb["loss_threshold"])
            else:
                bad = z > fb["mad_z_threshold"] or (loss or 0.0) > fb["loss_threshold"]
            if not bad:
                hist.append(res)
                del hist[:-fb["history"]]
            mem["fb_streak"][pair] = mem["fb_streak"].get(pair, 0) + 1 if bad else 0
            mem["fb_last"][pair] = "bad" if bad else "ok"
            why = "ok"
        r.update(used=True, predicted_ms=predicted, queue_ms=queue_ms, residual_ms=res, z=z,
                 degraded=bad, counters_explain=counters_explain, why=why)
        _tally(pair, links, mem, fb, on_link, bad_on_link, healthy_links)

    degraded_links = attribute(on_link, bad_on_link, healthy_links, fb)
    mem["fb_degraded"] = sorted(degraded_links)

    # raise / decay the feedback uncertainty per link
    for lid in set(mem["fb_u"]) | degraded_links:
        u = mem["fb_u"].get(lid, 0.0)
        u = min(1.0, u + fb["u_step"]) if lid in degraded_links else max(0.0, u - fb["u_decay"])
        if u > 0:
            mem["fb_u"][lid] = u
        else:
            mem["fb_u"].pop(lid, None)
    for lid, u in mem["fb_u"].items():
        if lid in state["links"]:
            state["links"][lid]["fb_u"] = u
    return state


def _tally(pair, links, mem, fb, on_link, bad_on_link, healthy_links):
    """Count a fresh, used pair on the links of its path: bad (confirmed streak) or healthy."""
    bad = mem["fb_streak"].get(pair, 0) >= fb["confirm_windows"]
    healthy = not bad and mem["fb_last"].get(pair) == "ok"
    for l in links:
        on_link.setdefault(l, set()).add(pair)
        if bad:
            bad_on_link.setdefault(l, set()).add(pair)
        elif healthy:
            healthy_links.add(l)


def attribute(on_link, bad_on_link, healthy_links, fb):
    """Links to blame. A link is degraded only if:
      - at least min_agreeing_agents BAD pairs cross it (absolute: one agent never flips a link),
      - they are a strict majority of the fresh agents crossing it,
      - no HEALTHY pair crosses it: a link that carries a pair whose RTT is fine is exonerated,
        so the blame lands on the links that only the bad pairs share."""
    out = set()
    for l, bad in bad_on_link.items():
        if l in healthy_links:
            continue
        need = (min(fb["min_agreeing_agents"], len(on_link[l]))
                if fb.get("legacy_logic") else fb["min_agreeing_agents"])
        if len(bad) >= need and 2 * len(bad) > len(on_link[l]):
            out.add(l)
    return out
