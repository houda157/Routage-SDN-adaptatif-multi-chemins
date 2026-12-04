import json, os, sys

ROOT = os.environ.get("SMALL_ROOT", "results_small_learned/t1")
LEGIT = {"10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4", "10.0.0.200"}
LINK = "s2-s6"

def read_cycles(d):
    out = []
    p = os.path.join(d, "controller.jsonl")
    if not os.path.exists(p):
        return out
    for line in open(p, encoding="utf-8"):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("type") == "cycle" and r.get("state"):
            out.append(r)
    return out

def event_time(meta, default=40.0):
    for e in meta.get("events") or []:
        if e.get("label", "").startswith("netem"):
            return float(e["t_rel"])
    return default

def share_on_link(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    t_ev = event_time(meta)
    acc = {"before": [0, 0], "after": [0, 0]}
    for r in read_cycles(d):
        t = r["t"] - meta["t_start"]
        k = "before" if t < t_ev else "after" if t >= t_ev + 15 else None
        if k is None:
            continue
        for f in (r.get("state") or {}).get("flows", {}).values():
            p = f.get("path") or []
            if f.get("src") in LEGIT - {"10.0.0.200"}:
                acc[k][0] += 1
                acc[k][1] += LINK in {f"{p[i]}-{p[i+1]}" for i in range(len(p) - 1)}
    return {k: (b / a if a else float("nan")) for k, (a, b) in acc.items()}, t_ev

def detection(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    t_ev = event_time(meta)
    first = {}
    pre_bad = post_bad = 0
    fb_u_first = None
    for r in read_cycles(d):
        tr = r["t"] - meta["t_start"]
        s = r["state"]
        for pair, fb in (s.get("feedback") or {}).items():
            if fb.get("degraded"):
                if pair not in first:
                    first[pair] = round(tr, 1)
                if tr < t_ev:
                    pre_bad += 1
                else:
                    post_bad += 1
        u = (s.get("links") or {}).get(LINK, {}).get("fb_u")
        if u and u >= 0.5 and fb_u_first is None:
            fb_u_first = round(tr, 1)
    return dict(first=first, pre_bad=pre_bad, post_bad=post_bad,
                fb_u_first=fb_u_first, t_ev=t_ev)

def main():
    scen = sys.argv[1] if len(sys.argv) > 1 else None
    for sc in sorted(os.listdir(ROOT)):
        if scen and sc != scen:
            continue
        sdir = os.path.join(ROOT, sc)
        if not os.path.isdir(sdir):
            continue
        for vd in sorted(os.listdir(sdir)):
            vdir = os.path.join(sdir, vd)
            if not os.path.isdir(vdir):
                continue
            for sd in sorted(os.listdir(vdir)):
                d = os.path.join(vdir, sd)
                if not os.path.exists(os.path.join(d, "DONE")):
                    continue
                try:
                    sh, t_ev = share_on_link(d)
                    det = detection(d)
                except Exception as e:
                    print(sc, vd, sd, "ERR", repr(e)); continue
                b = f"{sh['before']:.2f}" if sh["before"] == sh["before"] else "-"
                a = f"{sh['after']:.2f}" if sh["after"] == sh["after"] else "-"
                ok = "PASS" if sh["after"] < sh["before"] / 2 else "fail"
                print(f"{sc:4s} {vd:18s} {sd:6s} share {b}->{a} [{ok}] "
                      f"fb_u_first={det['fb_u_first']} pair_first={det['first']} "
                      f"pre_bad={det['pre_bad']} post_bad={det['post_bad']} t_ev={det['t_ev']}")

if __name__ == "__main__":
    main()
