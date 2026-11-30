"""End-to-end feedback (owner: M2) - variant B6, study sections 7, 21 and 26.

Agents (tools/probe_agent.py, one per legit host) append RTT/loss windows to
$SDN_FEEDBACK_DIR/<host>.jsonl. Each cycle, apply():
  1. reads the new lines (only if the controller has a feedback dir; in replay, the
     recorded state["feedback"] is used instead),
  2. drops what is stale (older than agent_timeout_s) or implausible (RTT below what the
     link delays allow, above max_rtt_ms, loss outside [0, 1]),
  3. compares the observed RTT p95 with the RTT the controller PREDICTS for that pair's
     current path (2 x sum of link delays + host links): residual = observed - predicted,
  4. robust z-score of the residual against the pair's own history (median / MAD),
  4b. an ABSOLUTE excess over that median also counts as a delay degradation, so a hidden
      +30 ms step is not diluted by the MAD of normal queueing (the counters gate still
      applies: high utilisation already explains RTT),
  5. when z > mad_z_threshold for confirm_windows windows AND the counters do NOT already
      explain it (every link of the path under counter_util_max) AND the agents agree
     (a link is degraded only if a MAJORITY of the fresh agents crossing it say so, and at
     least min(min_agreeing_agents, agents on that link)): one lying agent among healthy
     ones changes nothing (scenario S10). Then it raises the
     uncertainty term of the links of that path: link["fb_u"] in [0, 1], used by
     cost.link_cost as U_e = max(1 - q_e, fb_u). It decays when the path is healthy again.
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


def apply(state, mem, cfg):
    fb = cfg["feedback"]
    if "fb_reader" not in mem:
        mem["fb_reader"] = Reader(os.environ.get("SDN_FEEDBACK_DIR"))
        mem["fb_hist"] = {}       # pair -> list of residuals
        mem["fb_streak"] = {}     # pair -> consecutive degraded windows
        mem["fb_u"] = {}          # link -> uncertainty raised by feedback
        mem["fb_seen"] = {}       # pair -> t of the last record used
        mem["fb_excess"] = {}     # pair -> last absolute excess over its median residual
    now = state["t"]
    if not state.get("feedback"):
        recs = mem["fb_reader"].poll()
        state["feedback"] = {f"{r['src']}>{r['dst']}": dict(r) for r in recs.values()}

    host_ms = 4 * cfg.get("experiment", {}).get("host_link_delay_ms", 0.5)
    on_link, bad_on_link = {}, {}       # link -> set of fresh agents / of agents saying "degraded"
    for pair, r in state["feedback"].items():
        r["age"] = now - r.get("t", 0.0)
        r["used"] = False
        if r["age"] > fb["agent_timeout_s"]:
            r["why"] = "stale"
            continue
        src, dst = pair.split(">")
        path = _path_of(state, src, dst)
        rtt, loss = r.get("rtt_p95_ms"), r.get("loss")
        if not path or len(path) < 2 or rtt is None:
            r["why"] = "no path or no RTT"
            continue
        links = _plinks(path)
        if any(l not in state["links"] for l in links):
            r["why"] = "unknown link"
            continue
        predicted = 2 * sum(state["links"][l]["delay_ms"] for l in links) + host_ms
        if rtt < fb["min_rtt_ratio"] * predicted or rtt > fb["max_rtt_ms"] or not 0.0 <= (loss or 0.0) <= 1.0:
            r["why"] = "implausible"
            continue
        if mem["fb_seen"].get(pair) == r.get("t"):
            r["why"] = "already used"
            r["used"] = True
            for l in links:
                on_link.setdefault(l, set()).add(pair)
                if mem["fb_streak"].get(pair, 0) >= fb["confirm_windows"]:
                    bad_on_link.setdefault(l, set()).add(pair)
            continue
        mem["fb_seen"][pair] = r.get("t")
        res = rtt - predicted
        hist = mem["fb_hist"].setdefault(pair, [])
        z = 0.0
        med = 0.0
        if len(hist) >= fb["min_history"]:
            med = statistics.median(hist)
            mad = statistics.median([abs(h - med) for h in hist])
            z = (res - med) / (1.4826 * mad + fb["mad_floor_ms"])
        excess = res - med if len(hist) >= fb["min_history"] else 0.0
        counters_explain = max(state["links"][l]["util"] for l in links) >= fb["counter_util_max"]
        # A delay step can be diluted by the MAD of normal queueing, so an absolute excess over
        # the pair's median is a second signal. The counters gate still applies (path max util):
        # high utilisation already explains RTT, so this only catches hidden delay like S11.
        delay_bad = fb.get("excess_ms_threshold", 0.0) > 0 and excess > fb["excess_ms_threshold"]
        z_or_loss_bad = z > fb["mad_z_threshold"] or (loss or 0.0) > fb["loss_threshold"]
        bad = (delay_bad or z_or_loss_bad) and not counters_explain
        if not bad:
            hist.append(res)
            del hist[:-fb["history"]]
        mem["fb_streak"][pair] = mem["fb_streak"].get(pair, 0) + 1 if bad else 0
        mem["fb_excess"][pair] = excess
        r.update(used=True, predicted_ms=predicted, residual_ms=res, z=z, excess_ms=excess,
                 degraded=bad, counters_explain=counters_explain, why="ok")
        for l in links:
            on_link.setdefault(l, set()).add(pair)
            if mem["fb_streak"][pair] >= fb["confirm_windows"]:
                bad_on_link.setdefault(l, set()).add(pair)

    degraded_links = set()
    for l, bad in bad_on_link.items():
        n = len(on_link[l])
        # ABSOLUTE minimum (not min(min_agreeing, n)): a single agent, however wrong or
        # malicious, can never flip a link on its own (S10 outvoting, section 26).
        if len(bad) >= fb["min_agreeing_agents"] and 2 * len(bad) > n:
            degraded_links.add(l)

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
