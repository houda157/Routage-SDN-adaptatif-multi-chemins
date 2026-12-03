Note: the intermediate result folders mentioned below were removed from main; `results/` and `figures/` now hold the final campaign (code aa381ce).

# Fixes after the 28-29/11 campaign (`results_after_run/`)

Branch `fixes-after-run`, made from `after-run`. `main`, `after-run`, `results_after_run/` and
`figures/` are unchanged. Every number below comes from the logs in `results_after_run/`
(t_rel = seconds from traffic start, measurement window 20-120 s, attacks/events at 40 s).

| # | Bug | Cause (from the logs) | Fix | Test |
|---|---|---|---|---|
| 1a | S5 goodput `nan` (every variant), S3 B5 goodput too low | iperf3 interrupted at the end of the run writes `iperf_json_finish: pthread_mutex_lock: Success` before the JSON and `iperf_errexit: pthread_mutex_unlock: Invalid argument` after it. `json.load` failed and `metrics.goodput` skipped the file. 72/72 S5 files and 53/300 S3 files hit; their data (117-118 intervals) was intact. | `analysis/metrics.py` `read_iperf_json`: decode the first JSON object after the first `{` (`json.JSONDecoder().raw_decode`); files without a JSON object are still skipped. | `test_m5_decision.py::test_iperf_json_with_junk_lines_is_parsed` |
| 1b | `results/pre_freeze/t1/S2/B0/seed1` was counted in `figures/runs.csv` (S2 B0 had 4 runs) | `all_runs` skipped only `smoke`. | Also skip any run dir whose relative path contains `pre_freeze`. | `test_all_runs_skips_smoke_and_pre_freeze` |
| 2 | Legit hosts flagged and metered with no attack: S2 B6 seed3 all 4 clients metered (19.0, 22.0, 25.0, 28.0 s; goodput 8.48 vs 22.3 Mbit/s for seeds 1-2); S2 B6 seeds 1-2 h4 metered; overnight `CHECK FAIL S4 B5 no legit flagged: 10.0.0.4 confirmed` | The 20 s detector warm-up started at the controller's first cycle, ~8 s before traffic, and ended at t_rel ~12 s: the baseline was learned on the legit TCP ramp (S2 B6 seed3, h2: 0.33-0.67 MB/s in warm-up, 1.3-2.05 MB/s at 16-19 s, raw score 1.0). | `sdn_mp/detector.py`: the warm-up clock starts at the first cycle with a flow in `state["flows"]`; the first `detector.zscore_warmup_skip_s` (new, 10 s) are skipped, then `zscore_warmup_s` (20 s) are learned: baseline ~10-30 s, attacks at 40 s. Score 0 for everyone until the baseline exists. | `test_m3_security.py::test_warmup_starts_at_first_flow_and_skips_the_tcp_ramp` (old detector tests moved by 10 s) |
| 3a | Release impossible after a drop: S4 B5 attackers dropped at 57.9 s, never released; S3 B5 server 10.0.0.200 dropped at 57.0 s, never released | After the drop the source's flow rules idle out (last `flow_end` 68.0 s), telemetry forgets it, the detector stops scoring it (last score 67.0 s) and `mitigation.decide` only looked at sources present in `scores`. | `sdn_mp/mitigation.py`: a mitigated source absent from `scores` counts as calm (score 0), so `calm_since` starts and it is released after `release_after_s`. | `test_dropped_source_that_goes_silent_is_released` |
| 3b | S3 B5: metered legit clients kept a high score for ~40 s while sending 2-6 pkt/s | CUSUM latch: `raw = max(raw, 0.8)` while S > `cusum_h`; S kept growing (src_diversity of the metered flash-crowd flows stayed at 6). raw was exactly 0.8 from 56 to 95 s. | `Detector.reset_cusum(ip)`, called by the pipeline when a source is metered or dropped. | `test_mitigation_resets_the_cusum_of_the_source` |
| 3c | Nothing was ever released in a 100 s run | `release_after_s: 30` with `ewma_tau_down_s: 15`: longest calm streak after a meter in S3 B5 was 18.1 s. | `mitigation.release_after_s: 15`. | same test checks the value |
| 4a | S11 B6: feedback did not see the +30 ms netem fault clearly | The residual used RTT p95, inflated by iperf queueing (residual 48-137 ms before the fault, so a wide MAD and z only 3.3-4.5), while the median jumped 12 -> 72-90 ms. | `feedback.rtt_stat: p50` (new, default; `p95` still possible; falls back to p95 if p50 is missing). | `test_feedback_uses_p50_and_counters_explain_holds_the_streak`, `test_feedback_p95_rtt_stat_still_available` |
| 4b | S11 B6: fb_u never raised (no `fb_u` on any link of the run) | Degraded at 47.6 s (streak 1), then at 52.6 s `counters_explain` (s1-s2 at 85 %) reset the streak to 0, degraded again at 57.6 s (streak 1): `confirm_windows: 2` was never reached. | When the counters explain a window it **holds**: the streak is not reset and the window is not added to the history; `why = "counters explain"`. | same test |
| 5 | S3: 5 cycles failed with `OverflowError('math range error')` | `phi3 = exp(k * (u - u0))` with a huge u from a counter glitch. | `sdn_mp/cost.py`: exponent clamped at 50. | `test_m5_decision.py::test_phi3_does_not_overflow_on_a_huge_utilisation` |
| 6 | S1 B6: 19.8 reroutes/min with no event (seed1: 33 in the window, all `optimizer`) | Flows ping-pong between s1-s2-s6 and s1-s3-s6 right after `hold_time_s` (10 s): moved away at util ~0.82, back at ~0.43; 27 returns to the previous path within 30 s in one run. | `sdn_mp/guard.py`: a flow moved less than `guard.min_return_s` (new, 30 s) ago is never moved back to the path it just left; the pipeline records that path in `mem["prev_path"]`. | `test_guard_blocks_return_to_the_path_just_left`, `test_pipeline_records_the_path_a_flow_left` |

Not a bug: the `link_down` reroutes in S1 B6 (40 per run) all come from the `port_status` down
events of the Mininet teardown at t_rel ~125 s, after the window; `metrics.py` does not count them.

## Results

- `figures_after_run_fixed/`: the after-run report regenerated from `results_after_run/` with
  **only** fix 1 (metrics), the controller code of the campaign is unchanged there. 204 runs (was
  205: the pre_freeze run is gone). `hypotheses.md` is identical to `figures/hypotheses.md` (no
  hypothesis uses S5 goodput or S3 B5). New goodput (mean of 3 seeds, Mbit/s): t1 S5 B2 10.92,
  B3 11.87, B5 9.91, B5-LGBM 10.92 (all were `nan`); t1 S3 B5 4.37 (was 1.57); t1 S2 B0 9.60 (was
  9.63 with the pre_freeze run); t3 S12 B6 26.74 (was 26.65).
- Fixes 2-6 change the controller: only new runs show them, see below.

## Re-run the detector variants (Linux testbed)

```bash
git switch fixes-after-run
./tools/rerun_detector.sh --list        # plan: 120 runs, about 4 h 46 min, 29 variant dirs copied
sudo ./tools/rerun_detector.sh          # log: results_rerun/rerun.log
```

It re-runs B3, B4, B5, B5-LGBM and B6 for every topo/scenario/seed present in
`results_after_run/` into `results_rerun/` (2.3 min per T1/T2 run, 3.5 min per T3 run). Order:
copy the runs without a detector (B0, ECMP, B1, B2, B2-LP) unchanged and gunzip their
`controller.jsonl`, run seed 1 of S1 B6, S4 B5, S11 B6 (and S11 B5 as reference) and print
`tools/check_constants.py results_rerun/t1`, run the rest, then re-run the 3 runs without detector
whose cycles failed with the phi3 `OverflowError` (fix 5: t3 S12 B2 seeds 1 and 3, t3 S12 ECMP
seed 1; their copy is replaced), then `analysis/report.py --results results_rerun --out
figures_rerun`. Resumable: finished runs (DONE) are skipped, failures go to
`results_rerun/failed.txt`. B5-LGBM uses `ml/model.pkl` (tracked in git).

## KeyError in feedback after the re-run (fix 4 follow-up)

| Bug | Cause | Effect | Fix | Test |
|---|---|---|---|---|
| `cycle failed: KeyError('<src>><dst>')` in every B6 run of `results_rerun/` | Fix 4b: a window explained by the counters keeps the streak unchanged. When it was the FIRST window of a pair, `mem["fb_streak"][pair]` was never set, and the read `mem["fb_streak"][pair] >= confirm_windows` raised `KeyError`. | The whole control cycle failed (no decision that second): 1-12 lost cycles per B6 run (t1 S2 B6: 2 / 12 / 5, t1 S4 B6: 3 / 2 / 2, t3 S12 B6: 4 / 2 / 4, 1 in S1/S8/S10/S11). | Every read of the streak uses `mem["fb_streak"].get(pair, 0)`. | `test_m2_telemetry_ml.py::test_first_window_explained_by_counters_does_not_crash` |

Re-run only the B6 runs, in place in `results_rerun/` (Linux testbed):

```bash
git switch fixes-after-run && git pull --ff-only
./tools/rerun_b6.sh --list      # 21 B6 runs (t1 S1 S2 S4 S8 S10 S11, t3 S12, seeds 1-3), about 51 min
sudo ./tools/rerun_b6.sh        # log: results_rerun/rerun_b6.log
```

Each old B6 run dir is deleted just before its re-run; a finished re-run gets a `B6FIX` flag and is
skipped if the script is started again. Then `tools/check_constants.py results_rerun/t1` and
`analysis/report.py --results results_rerun --out figures_rerun`. Failures go to
`results_rerun/failed_b6.txt`.

## Flash crowd: mitigation guards (S3)

| Bug | Cause | Fix | Test |
|---|---|---|---|
| t1 S3 B5 (flash crowd, no attack): the 4 clients were metered and the server 10.0.0.200 was dropped; goodput 10.5 -> 4.1 Mbit/s | Each client opens 4 extra legit TCP flows at t0: its rates, new flows and `src_diversity` jump, and the server's reply traffic (ACKs, one reply flow per connection) grows with them. The detector confirms them and `mitigation.decide` acted on every confirmed source. | Two guards in `sdn_mp/mitigation.py` veto the **action** (meter, or meter -> drop). The detector, the scores, `suspect` and `confirmed` are unchanged. Both are on for every variant with mitigation (B5, B5-LGBM, B6), from `config/default.yaml`. | `tests/test_mitigation_guards.py` |

- `mitigation.protect_services: true`: a service host is never limited or blocked. A service is
  (i) a host with `role: server` in the topology file (T1 `srv`, T2 `srv1-3`, T3 `srv0-3`), or
  (ii) an IP that is the destination of flows from at least `mitigation.service_min_clients` (3)
  distinct sources in the current state. Sources already mitigated whose traffic is one-way
  (real attackers) are not counted as clients, so a flood does not turn its target into a
  protected service and a set of attackers cannot shield one another.
- `mitigation.two_way_veto: true`: a source whose traffic is answered is never limited or
  blocked. Ratio = packets of the exact reverse flows (`dst>src`, same protocol, swapped ports,
  from the flow counters the controller already polls on the host switches) / forward packets,
  summed over `mitigation.two_way_window_s` (5 s, so a reroute that restarts one direction's
  counters for a cycle does not flip a client to one-way). Veto if ratio >=
  `mitigation.two_way_min_ratio` (0.25). Forward packets include the source's
  `new_flows_rate`: the first packet of each flow goes through Packet-In / Packet-Out and is
  never in a flow counter.
  - TCP iperf3 client: data flow + ACK flow on the reversed 5-tuple, ratio about 0.5 (delayed
    ACKs): vetoed. The server: its replies are answered by the data, ratio about 2.
  - S4 (`hping3 --udp -k -s 40000 -p 80`, 1000 pkt/s): no listener on UDP 80, the server only
    sends ICMP port unreachable. That is protocol 1 with ports 0/0, a different flow, never the
    reverse 5-tuple, and the kernel rate-limits it to about 1/s. Ratio 0: still metered at
    t, dropped at t + `drop_after_s`.
  - S5 (`hping3 --udp` without `-k`, 300 pkt/s x 64 B, a new source port per packet): UDP, not
    TCP SYN. Reverse = ICMP errors again, not counted; forward = 300 new flows/s. Ratio 0.
    (If S5 were TCP SYN to a closed port, each RST would be on the exact reverse 5-tuple and the
    packet ratio would be about 1: this veto would then protect it. It is not the case.)
  - S6 (legit host, 1000 pkt/s UDP burst to port 9 on top of its TCP flows): about 1 ACK per
    2 TCP packets against 1000 one-way UDP packets/s, ratio about 0.1 during the burst: it can be
    metered as before, and is released after the burst.
- Every veto is logged in the per-cycle JSON record: `info.mitigation_vetoes` =
  `[{"ip", "reason": "service" | "two_way", "action": "meter" | "drop", "ratio"}]`.
- Limit: a TCP flood that completes handshakes and gets ACKs (not in our scenarios) is two-way
  and would be vetoed; such a source is still scored, pinned on its path and counted in the link
  risk (B3+), only not limited.

Check on the Linux testbed (12 runs, about 28 min, new folders only):

```bash
git switch fixes-after-run && git pull --ff-only
./tools/rerun_crowd.sh --list   # t1, S3 and S4, B5 and B6, seeds 1 2 3
sudo ./tools/rerun_crowd.sh     # results_rerun_crowd/ + figures_rerun_crowd/, log rerun_crowd.log
```

Expected: S3 B5/B6 no `mitigation` record for 10.0.0.1-4 or 10.0.0.200 (vetoes in the cycle
records instead), goodput back near the B4 value; S4 B5/B6 a1/a2 metered then dropped as before.
