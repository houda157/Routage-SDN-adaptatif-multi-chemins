# M2: telemetry, B6 end-to-end feedback, LightGBM

Branch `m2-telemetry-ml`.

## What is in the branch
| File | What it does |
|---|---|
| `sdn_mp/telemetry.py` | New feature `src_diversity` (distinct destination ip:port per source), listed in `detector.features`. |
| `tools/probe_agent.py` | Agent inside each legit host: pings its server every 0.5 s, writes RTT p50/p95 and loss every 5 s to `<run>/feedback/<host>.jsonl`. Modes `ok`, `lie`, `silent` for S10. |
| `sdn_mp/feedback.py` | **B6**. Observed RTT vs RTT predicted from link delays, robust z-score (median/MAD), confirmed over 2 windows, only when counters do not already explain it, and only if a majority of the agents on that link agree. Then it raises `fb_u` on those links, which enters the cost as U_e. Never touches the detector or mitigation. Stale (> 12 s) or implausible reports are ignored. |
| `sdn_mp/cost.py` | `U_e = max(1 - q_e, fb_u)`. |
| `run.py` | Starts one probe agent per legit host in EVERY variant (same probe traffic for all), passes `SDN_FEEDBACK_DIR` to the controller. `ctx.agent(host, mode, fault_start, fault_duration)` for scenarios. |
| `scenarios/endpoint.py` | **S10** faulty feedback (one agent lies, one is silent, no real problem) and **S11** hidden degradation (+30 ms netem on a link, invisible to counters). |
| `ml/export_dataset.py`, `ml/train.py`, `ml/convert_public.py` | LightGBM pipeline, see `ml/README.md`. |

## Run on Linux
```bash
sudo ./venv/bin/python run.py --scenario S11 --variant B6 --seed 1
sudo ./venv/bin/python run.py --scenario S11 --variant B5 --seed 1   # compare (H4)
sudo ./venv/bin/python run.py --scenario S10 --variant B6 --seed 1   # must show no mitigation
```
Check `results/t1/S11/B6/seed1/feedback/*.jsonl`: one line every 5 s per legit host.

## What to check
- S11: B6 reroutes off the delayed link about 10-15 s after t0 (2 windows of 5 s); B5 never does.
- S10: no `mitigation` line at all; reroutes of B6 close to B5 (the liar is outvoted).
- B5-LGBM: `ml/model.pkl` present on the Linux machine, otherwise it is just B5.
