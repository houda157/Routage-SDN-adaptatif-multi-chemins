"""Targeted mitigation (owner: M3) - variant B5, study section 25.

Only CONFIRMED high-confidence sources are acted on, at the ingress switch:
  meter (rate limit) first -> drop if still suspect after drop_after_s
  -> release when the score stays under release_threshold for release_after_s.
A mitigated source that is no longer scored at all (silent: after a drop its flow rules
expire, telemetry forgets it, the detector stops scoring it) counts as calm (score 0);
otherwise it could never be released (after-run S4 B5: drop at 57.9 s, never released).
Output: {ip: "meter" | "drop" | "release"} = changes to apply this cycle.
"""


def decide(scores, t, mem, cfg):
    m, d = cfg["mitigation"], cfg["detector"]
    active = mem.setdefault("mitigated", {})      # ip -> {"action", "since", "calm_since"}
    actions = {}
    silent = {"score": 0.0, "confirmed": False}
    for ip in list(scores) + [ip for ip in active if ip not in scores]:
        s = scores.get(ip, silent)
        cur = active.get(ip)
        if cur is None:
            if s["confirmed"] and s["score"] >= m["act_score"]:
                active[ip] = {"action": "meter", "since": t, "calm_since": None}
                actions[ip] = "meter"
            continue
        if s["score"] < d["release_threshold"]:
            cur["calm_since"] = cur["calm_since"] or t
            if t - cur["calm_since"] >= m["release_after_s"]:
                del active[ip]
                actions[ip] = "release"
            continue
        cur["calm_since"] = None
        if cur["action"] == "meter" and t - cur["since"] >= m["drop_after_s"] and s["score"] >= m["act_score"]:
            cur["action"], cur["since"] = "drop", t
            actions[ip] = "drop"
    return actions
