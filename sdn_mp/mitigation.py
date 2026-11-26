"""Targeted mitigation (owner: M3) - variant B5, study section 25.

Only CONFIRMED high-confidence sources are acted on, at the ingress switch:
  meter (rate limit) first -> drop if still suspect after drop_after_s
  -> release when the score stays under release_threshold for release_after_s.
Output: {ip: "meter" | "drop" | "release"} = changes to apply this cycle.
"""


def decide(scores, t, mem, cfg):
    m, d = cfg["mitigation"], cfg["detector"]
    active = mem.setdefault("mitigated", {})      # ip -> {"action", "since", "calm_since"}
    actions = {}
    for ip, s in scores.items():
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
