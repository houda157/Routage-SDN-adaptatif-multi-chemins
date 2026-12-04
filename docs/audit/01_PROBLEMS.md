# Backlog — one problem at a time

Status: `DONE` | `PARTIAL` | `OPEN` | `DEFERRED`. Evidence is a command/output or a file:line.

> 2026-12-01: the statuses below are superseded by `04_TEAM_FIXES.md` (team branches
> `fix/talel-points` / `fix/talel-points-split`, full 204-run rerun). Most are DONE there;
> still open: P9, P10, P12, P19, P22, P24; partial: P7, P17, P21.

| # | Problem | Status | Evidence | Next action |
|---|---|---|---|---|
| P1 | Analysis ignored `.gz` logs; `report.py` crash | DONE | `report.py --results results_after_run` → 205 runs | — |
| P2 | `report.py` KeyError on missing metric column | DONE | `.get(metric)` + identical hypotheses | — |
| P3 | `convert_public.py` BOM / InSDN headers / units / NaN / silent `--max-rows` | DONE | BOM + `Start Time/Fwd Packets/Fwd Bytes` convert OK; `--dur-unit`; warning | add real dataset unit detection if a real file disagrees |
| P4 | `ml/data/local.csv` was a 16-run subset | DONE | regenerated 205 runs / 166 123 rows | — |
| P5 | Old model weak (precision 0.39) | DONE | new precision 1.0 / recall 0.957 on S7 | see P18 (verify) |
| P6 | No calibration / no inference API | DONE | `ml/inference.py`, `calibration.pkl`, card fields | P19 integrate into controller if wanted |
| P7 | Feedback `fb_u` never raised in any run | PARTIAL | logged max fb_u = 0 (all scenarios) | P15/P16 then Linux rerun |
| P8 | `max_decisions_per_s` defined but unused | OPEN | no reference in `sdn_mp/` | delete or implement as monitor rate limit |
| P9 | PCA/SVD announced (§20) but absent | OPEN | grep: no PCA/SVD in `sdn_mp/` | implement or remove from scope |
| P10 | No RF/XGBoost benchmark vs LightGBM | OPEN | `train.py` only LGBM | add ablation A2b |
| P11 | `r_hard` absolute (not percentile) | OPEN | `pipeline._forbidden` uses `r_hard=0.8` | test percentile-99 variant |
| P12 | `phi3` exponential not compared to ReLU/Taylor | OPEN | `cost.phi` only | add `phi_relu`, ablation |
| P13 | LP fractional → rounding can violate capacity | OPEN | `optimizer.py` rounding + repair | quantify LP vs greedy after rounding |
| P14 | Feedback predicted RTT ignores bufferbloat | OPEN (major) | residual 50–130 ms while `predicted≈12 ms` | queue-aware prediction or p50/p95-tail signal |
| P15 | S10 false positives from benign queueing | OPEN | sim thr=50: S10=49 cycles with fb_u | require step & no util rise, or CUSUM |
| P16 | Link attribution of a path-level RTT is confounded | OPEN | same excess added to all path links | per-link differential / traceroute-like probes |
| P17 | 100 s runs + 20 s warmup leave few points | OPEN | `experiment.duration_s=100` | longer runs or virtual clock |
| P18 | Perfect PR-AUC on S7 may be trivial separation | OPEN | PR-AUC 1.0, FPR 0 | per-feature attacker/legit separation analysis |
| P19 | Detector still uses raw score, not calibrated | DEFERRED | `detector.py` calls `predict_proba` | enable only after re-tuning thresholds |
| P20 | sklearn "feature names" warning from inference | OPEN (minor) | warning on predict | fit/predict with same array type |
| P21 | B6 feedback reroutes LESS off degraded link than B5 (S11) — contradicts H4 | OPEN | overnight.log CHECK FAIL S11 | reproduce on WSL; compare B5 vs B6 path share |
| P22 | Legit host 10.0.0.4 flagged suspect in S4 B5 — false positive | OPEN | overnight.log CHECK FAIL S4 | inspect detector score for 10.0.0.4; tune thresholds |
| P23 | S1 B6 few reroutes (19.8/min) — path adaptation weak | OPEN | overnight.log CHECK FAIL S1 | check optimizer/guard settings |
| P24 | S5 B5 errors=495 — high execution error count | OPEN | overnight.log summary S5 | read S5 B5 controller.out / errors |
| P25 | `max_decisions_per_s` unused | OPEN | grep no usage in sdn_mp/ | delete or implement |

## Order proposed
1. **P21 (B6 vs B5 on S11)** → P22 (S4 legit false positive) → P23 (S1 few reroutes) → P14/P15/P16 (feedback model).
2. P18 (model sanity / PR-AUC=1.0) → P10 (benchmark) → P19.
3. P8, P9, P11, P12, P13, P17, P24, P25.



for an llm doen si doe  on other computer not for yours recheck all problems oen by one ..