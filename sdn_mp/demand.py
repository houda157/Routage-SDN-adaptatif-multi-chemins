"""Flow demand estimate (owner: M1), study section 11 ("latent demand").

The optimizer places flows by their rate b_f. The MEASURED rate is not the demand:
  - a TCP flow squeezed on a congested link sends only its share, so it looks small and the
    optimizer keeps piling flows there;
  - right after a reroute or a new rule, the counters restart: the flow reads 0 bit/s for a
    cycle or two and looks like it needs nothing.
estimate() keeps, per flow, a slowly decaying PEAK of its measured rate and uses
    b_f = max(measured, peak)   when the flow is squeezed (a path link >= congested_util)
                                or its counters just restarted (age since move < settle_s),
    b_f = measured              otherwise (the flow really slowed down).
The measured value stays in "bps_measured" so logs and analysis can compare both.
"""


def estimate(state, mem, cfg):
    d = cfg["demand"]
    if not d["enabled"]:
        return state
    peak = mem.setdefault("demand_peak", {})
    now, dt = state["t"], state.get("dt", 1.0)
    decay = 0.5 ** (dt / d["peak_half_life_s"])
    links = state["links"]
    for key, f in state["flows"].items():
        bps = f.get("bps", 0.0)
        f["bps_measured"] = bps
        p = f.get("path") or []
        lids = [f"{p[i]}-{p[i + 1]}" for i in range(len(p) - 1)]
        squeezed = any(links.get(l, {}).get("util", 0.0) >= d["congested_util"] for l in lids)
        moved = f.get("last_move")
        settling = (moved is not None and now - moved < d["settle_s"]) or f.get("age", 1e9) < d["settle_s"]
        pk = max(bps, peak.get(key, 0.0) * decay)
        peak[key] = pk
        if squeezed or settling:
            f["bps"] = pk
    for key in list(peak):
        if key not in state["flows"]:
            del peak[key]
    return state
