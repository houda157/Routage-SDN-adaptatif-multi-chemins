# Team fix branches vs our P1–P25 (audit 2026-12-01)

Compared our review branch `feature/talel-review` (HEAD 73ad4b7) against the newer team
branches fetched from origin:

| branch | head | date | note |
|---|---|---|---|
| `origin/fix/talel-points` | 4fe9578 | 2026-11-30 | first fix pass (`docs/FIXES-after-run.md`) |
| `origin/fix/talel-points-split` | 497abd5 | 2026-12-01 | **superset** — adds grouped ML split, rate limit, LP repair, r_hard modes, warm-up 10 s, full re-run |
| `origin/main` | 622acb8 | 2026-11-28 | NOT updated; the fixes are not merged yet |

The newest branch was validated by a full 204-run campaign: `results_rerun_full/aa381ce/`
(log 4178 lines, ends 2026-12-01 01:43) and `figures_rerun_full/aa381ce/` (runs.csv, table.csv,
hypotheses.md). Everything below is backed by those artefacts or by `git grep` on the branch.

## Status recon (supersedes `01_PROBLEMS.md` for these items)

| # | Problem | Status now | Evidence |
|---|---|---|---|
| P1 | gz logs / report crash | **DONE** | logger gz + report 204 runs |
| P2 | report KeyError | **DONE** | `.get(metric)` |
| P3 | convert_public | **DONE** | took `e9da40e` (our tools) |
| P4 | 16-run local.csv | **DONE** | `96eb7b8`; model_card train_runs 178 |
| P5 | weak model | **DONE** | precision 0.961, recall 1.0, PR-AUC 0.9897 |
| P6 | calibration / inference API | **DONE** | `ml/inference.py`, card `calibration` |
| P7 | fb_u never raised | **PARTIAL** | S11 B6 share 0.66→0.53 (B5 0.72→0.69): feedback now acts, but H4 still `inconclusive` and team check still FAIL |
| P8 | max_decisions_per_s unused | **DONE** | `pipeline.py:82`, `tests/test_control_limits.py` |
| P9 | PCA/SVD absent | **OPEN** | `git grep PCA/SVD` → none |
| P10 | no RF/XGBoost benchmark | **OPEN** | none |
| P11 | r_hard absolute only | **DONE** | `cost.r_hard_mode: absolute\|percentile` + test |
| P12 | phi3 vs ReLU/Taylor | **OPEN** | only exponent clamp (fix 5); no comparison |
| P13 | LP rounding breaks capacity | **DONE** | `optimizer.repair_capacity` + test |
| P14 | predicted RTT ignores bufferbloat | **DONE** | `feedback.queue_delay_ms` (M/M/1) + p50 |
| P15 | S10 false positives | **DONE (empirical)** | table S10 B6 fp_suspect 0, fp_mitigations 0; H4b supported |
| P16 | path-level RTT attribution | **DONE** | per-link attribution + absolute quorum, `tests/test_feedback_attribution.py` |
| P17 | 100 s runs + 20 s warm-up | **PARTIAL** | warm-up 20→10 s; duration still 100 |
| P18 | PR-AUC 1.0 trivial | **DONE** | grouped 7/8-1/8 by run → PR-AUC 0.9897, `ml/sanity_check.py` |
| P19 | detector raw score uncalibrated | **OPEN/DEFERRED** | `detector.py:116` still raw `predict_proba` |
| P20 | sklearn feature-names warning | **DONE** | `feature_names_in_` in inference + detector |
| P21 | B6 leaves degraded link less than B5 | **PARTIAL** | direction now correct (B6 −0.13 vs B5 −0.03) but check `after < before/2` FAIL: 0.66→0.53 |
| P22 | S4 B5 legit flagged | **OPEN** | rerun_full check FAIL: seed1 flagged `10.0.0.1`, `10.0.0.3` (was `10.0.0.4`) |
| P23 | S1 B6 few reroutes (~19.8/min) | **DONE** | `guard.min_return_s=30`; check PASS 7.2/min |
| P24 | S5 B5 errors | **OPEN** | new full run S5 B5 seed1: **9260** `install not confirmed after 5 s` + 6 `NetworkXNoPath` |
| P25 | dup of P8 | **DONE** | see P8 |

## Post-fix team checks (`rerun_full` seed 1)

```
CHECK PASS  S1 B6 no legit flagged       flagged={}
CHECK PASS  S1 B6 few reroutes           7.2/min
CHECK PASS  S2 goodput B2>ECMP>B0        B0=9.51 ECMP=21.11 B2=26.06 Mbit/s
CHECK PASS  S4 B5 attackers metered      .101/.102 confirmed+meter+drop+release
CHECK FAIL  S4 B5 no legit flagged       {'10.0.0.3': [...], '10.0.0.1': [...]}   <-- P22
CHECK PASS  S11 B5 flows leave s2-s6     share 0.72 -> 0.69  (reference)
CHECK FAIL  S11 B6 flows leave s2-s6     share 0.66 -> 0.53  (needs < 0.33)       <-- P21
```

## New problems found while verifying (not in P1–P25)

- **N1 — teardown crash in `port_status`.** Every run's `controller.out` shows
  `networkx.exception.NetworkXNoPath: No path between s1 and s6` raised in
  `app.py:272 port_status → pipeline.py:99 reroute_broken → paths.shortest_by_delay`.
  When switches go down at Mininet teardown the graph loses the path and the handler throws
  (6+ tracebacks per run). Should catch `NetworkXNoPath` / check endpoints exist.
- **N2 — mass install timeouts under short-flow floods.** S5 B5 seed1 logs **9260**
  `{"type":"error","msg":"install not confirmed after 5 s"}` (S5 creates ~2891 flows/50 s).
  Confirmation deadline is too short for the flow churn, or the barrier wait is mis-scoped;
  it inflates `errors` and may explain part of P24.

## P21/P7 validation verdict (2026-12-02)

See `05_P21_VALIDATION.md`. Offline scratch tests **refute** B1 (trust the modeled
residual), the stability band, and queue-model calibration: each breaks S1/S10
specificity, and `min4` giving S10=0 is an artifact (S10 has a silent agent). The
util gate is necessary, not double counting. The +30 ms fault at ~85 % load is
inside the queue-model error band (S11 80 ~= S10 81 ~= S1 63 ms), and `q`/`delay`
are identical S1 vs S11, so counters cannot see it. The mechanism works but only
after ~80 s. Recommended next: option 2 — extend the S11 observation window or
score the post-detection tail, then a live rerun with all hypotheses re-checked.
No feedback code change.

## Suggested order now

1. P22 (S4 legit flagged) and P21 criterion — still the two red checks.
2. N1 (teardown exception) — cheap, pollutes every controller.out.
3. N2/P24 (install-not-confirmed storm).
4. P9, P10, P12, P19 — scope/benchmark items, decide keep or drop.
