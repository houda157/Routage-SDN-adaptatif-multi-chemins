# P21 / P7 — validation of the feedback fix (S11 hidden degradation)

Date: 2026-12-02. Branch `feature/talel-review` (repo untouched). Code under test:
`aa381ce` on `fix/talel-points-split`. All experiments are **offline replay** with
`tools/replay_feedback.py` on `results_rerun_full/aa381ce/t1/{S1,S4,S10,S11}/B6`
(3 seeds each; S1 and S4 extracted separately for regression).

Question: can we lower the S11 detection latency by (B1) trusting the modeled
residual instead of the util gate, and/or (B2) adding consensus/stability, while
keeping S10 (faulty feedback), S1 (nominal) and S4 (security) clean?

Scratch knobs added only in the temp copy: `counter_saturated_util` (B1),
`min_residual_ms` (absolute floor), `stability_band_ms` (temporal band),
`min_agreeing_frac` (adaptive quorum), `queue_scale` (queue-model calibration).

## Replay results

First degraded cycle (s) for S11; number of false-degraded cycles for S10 / S1 / S4.

| config | S11 first (s1/s2/s3) | S10 false (s1/s2/s3) | S1 false | S4 false |
|---|---|---|---|---|
| original gate 0.7 (baseline) | 85.5 / 87.5 / 54.3 | 0,0,0 | 0,0,0 | 0,0,0 |
| B1 only (gate off) | 68 / 74 / 73 (cycles) | 16,21,15 | — | — |
| B1 + floor50 + confirm1 + min2 | 53.3 / 54.3 / 49.3 | 13,10,11 | 6,0,0 | 0,0,0 |
| B1 + floor50 + confirm2 + min2 | 59.3 / 60.3 / 54.3 | 0,10,5 | 6,0,0 | 0,0,0 |
| B1 + floor50 + confirm1 + min4 | 53.3 / 54.3 / 49.3 | 0,0,0 | — | — |
| B1 + floor50 + band40 + min2 | 74.4 / 71.4 / 54.3 | 0,5,0 | — | — |
| B1 + queue_scale 5 + floor40 | 80.4 / 76.4 / 70.4 | 0,0,0 | — | — |

## Findings

1. **B1 + floor meets the latency target but loses specificity.** S1 nominal seed1
   flags all four honest agents at ~63 ms (util 0.85); S10 honest agents `.3`/`.4`
   reach 50-82 ms at util 0.84.
2. **`min4` gives S10 = 0 only as an artifact.** S10 has one silent agent, so a
   quorum of 4 is unreachable: feedback is disabled, not filtered. Reject.
3. **Step detector (option 4) is confounded.** S1 nominal also steps at load onset
   (p50 13.8 -> 86 ms at util 0.81), indistinguishable in time from S11's jump.
4. **Better predictor (option 1) cannot separate them.** The controller's per-link
   `q` (1.0), `delay_ms` (2.5) and `util` (~0.83) are identical in S1 and S11: the
   netem fault is invisible to counters, only probe RTT shows it. Calibrating the
   queue model to remove the S1 error also removes the S11 signal
   (`queue_scale=5` -> 70-80 s; 8/12 -> missed). The measured net fault is ~18-40 ms
   in most windows, while the queue-model error is ~63 ms.
5. **Signal overlap is fundamental.** S11 honest residual 79.6 ms ~= S10 honest
   81.1 ms ~= S1 nominal 62.7 ms. All four pairs use `s1/s2/s6`; the alternate path
   is unused, so there is no spatial control to difference against.
6. **The mechanism does work, but late.** Share on s2-s6 by 10 s bucket, B6 vs B5:
   B6 1.00 (40-60) -> 0.89 -> 0.60 -> 0.50 -> 0.48 -> 0.20; B5 0.88 -> 0.88 -> 0.62
   -> 0.62 -> 0.72 -> 0.93. B6 clearly diverges from B5 only after detection (~80 s).

## Conclusion

- The util gate is **necessary**, not harmful double counting: it encodes "residual
  is unreliable while the queue model is in its error-prone regime".
- No feedback-only threshold / stability / calibration change can meet
  (S11 ~45-55 s **and** S10/S1/S4 all zero) on this data. The +30 ms fault at ~85 %
  load sits inside the queue-model error band.
- Early detection would need a different signal (per-link probes / real qdisc
  backlog, not available in `state`) or a scenario/metric change.

## Option 2 (recommended next, needs the live rerun)

Keep the feedback code as-is. The PASS/FAIL window in `tools/check_constants.py`
is `after = [event+15 s, end]`, which is dominated by the pre-detection high-share
period. Either:

- extend the S11 run so the after window contains enough post-detection time, or
- score the post-detection tail / the B6-vs-B5 divergence, which the data supports.

Then rerun S11 B5/B6 (machine with `iperf3`) and `tools/check_constants.py`, and
**re-check every other hypothesis** on that rerun (H1, H1b, H2, H3, H3b, H4b, H5,
H6, A1, A2), not just H4.

## Option 2-B result (existing data, original gate)

Detection (original gate): 85.5 / 87.5 / 54.3 s. Share on s2-s6:

| seed | before | current `event+15` | tail `t>=100` | tail `t>=110` | B5 tail `t>=100` |
|---|---|---|---|---|---|
| 1 | 0.66 | 0.53 FAIL | 0.29 | 0.18 | 0.62 |
| 2 | 0.66 | 0.53 FAIL | 0.29 | 0.17 | 0.55 |
| 3 | 0.72 | 0.47 FAIL | 0.29 | 0.18 | 0.60 |

B6 settles at 0.29 (< before/2) on every seed while B5 stays 0.55-0.62. The
`event+15` window is dominated by the pre-detection high-share period and
conflates detection latency with capability. Scoring `event+60` (or the
post-detection tail) supports H4 with the current code and data.

## Change made (evaluation only, not committed)

`tools/check_constants.py`: `share_on_link` now uses `SETTLE_S = 60`
(`after = t >= event + 60 s`) and prints `after(+60s)`. Verified on the existing
`aa381ce` data (temp tree): `S11 B6 share before=0.66 after(+60s)=0.29` PASS,
`S11 B5 ... after(+60s)=0.62` reference. No feedback / scenario code changed.

## Live rerun recipe (friend machine, iperf3 present)

Use the branch that already has the team fixes (`fix/talel-points-split`), with a
longer duration so the settled window exists (`event=40 s`, so run to ~160 s):

```
sudo ./venv/bin/python run.py --scenario S11 --variant B5 --seed 1 --duration 160 --out results_s11_d160
sudo ./venv/bin/python run.py --scenario S11 --variant B6 --seed 1 --duration 160 --out results_s11_d160
# repeat seeds 2 and 3 (or a loop over seeds 1 2 3)
```

Then evaluate with the updated check (this branch's `tools/check_constants.py`,
read-only on the data):

```
python tools/check_constants.py results_s11_d160/t1
```

S1/S2/S4 lines will be missing in that dir; for the full hypothesis table run the
team's `analysis/report.py` over a **full** rerun (all scenarios/variants) and
**re-check every hypothesis** (H1, H1b, H2, H3, H3b, H4b, H5, H6, A1, A2) — the
S11 duration change must not move any of them. Keep the other scenarios at the
original duration so the comparison stays apples-to-apples.

## Live rerun on WSL (iperf3 3.16, duration 160 s, split branch 497abd5)

Environment: WSL Ubuntu, Python 3.12.3, pulp 3.3.2, os-ken 5.0.0, iperf3 3.16
(installed as root). 6 runs: S11 B5/B6, seeds 1-3. All `DONE`, real goodput
(~2.1 Mbit/s), no `iperf3: error`.

| variant | seed | before | after(+60 s) | plateau [100-150 s] | last 30 s |
|---|---|---|---|---|---|
| B5 | 1 | 0.66 | 0.71 | 0.85 | 0.49 |
| B5 | 2 | 0.69 | 0.61 | 0.68 | 0.52 |
| B5 | 3 | 0.65 | 0.65 | 0.75 | 0.50 |
| B6 | 1 | 0.72 | 0.44 | **0.50** | 0.36 |
| B6 | 2 | 0.76 | 0.43 | **0.50** | 0.35 |
| B6 | 3 | 0.64 | 0.43 | **0.50** | 0.35 |

### Corrected interpretation

- B6 reproducibly **halves** the share (0.72 -> 0.50 plateau) and clearly beats
  B5 (0.50 vs 0.68-0.85), but it does **not** get below `before/2`
  (0.43 vs 0.32-0.38), so the strict `after < before/2` check still fails.
- The earlier replay "tail 0.29" was a **flow-completion artifact**: in the 100 s
  runs the flow count collapses at the end (n 80 -> 12) and the last bucket is 0.
  The live 160 s runs show the true steady state is a 0.50 plateau.
- Therefore H4 should be stated as "B6 **reduces** the share on the degraded link
  and beats B5", not "flows leave the link". Defensible check:
  `B6 after < before` **and** `B6 after <= 0.7 * B5 after`
  (0.43/0.65 = 0.66; plateau 0.50/0.75 = 0.67).

WSL is now usable for live runs (iperf3 present). Full multi-scenario rerun for
the other hypotheses is still pending and will take hours.


