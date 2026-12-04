# 10 — All final results, feedback A/B, and discussion

Branch: `experiments/final-clean-ab`
Date: 2026-12-04
Primary clean data: `results_clean/` (204 runs, seeds 4-6)
Feedback A/B: `results_ab/` (12 runs) + `results_ab_rep2/` (3 replicate runs)

This is the consolidated results/experiments document. It supersedes the
earlier partial tables for interpretation; `09_FINAL_COMPARISON.md` remains the
detailed clean-campaign report, and `08_EVALUATION_LEAKAGE.md` records the
leakage/validity history.

## 1. What is being compared

| Set | Model / feedback | Seeds | Runs | Role |
|---|---|---|---:|---|
| `results_clean/` | new `runs`-split model; current feedback | 4-6 | 204 | **primary evidence** |
| `results_rerun_full/aa381ce/` | old model; old feedback | 1-3 | 204 | old baseline |
| `results_rerun_full/nogit/` | new model; current feedback | 1-3 | 118 | partial in-sample only |
| `results_after_run/` | old model; old feedback | 1-3 | 217 | historical archive |
| `results_ab/` | new model; 4 feedback arms | 4-6 | 12 | controlled feedback A/B |
| `results_ab_rep2/` | new model; 3 arms | 5 | 3 | seed-5 replicate |

The model was trained on seeds 1-3 only. Seeds 4-6 are genuinely held out.
`nogit` is incomplete and must not be used alone.

## 2. Clean campaign: final headline results

204/204 valid runs, no `iperf_*.json` below 2 KB. Three bad runs were rerun:
`t1 S11 B5 seed5`, `t2 S2 B0 seed6`, `t1 S6 B5-LGBM seed6`.

| Hypothesis / area | Clean verdict | Key number |
|---|---|---|
| H1 S2 — multipath | **supported** | B2 26.7 vs B1 14.8 Mbit/s; +11.9 ± 11.7 |
| H1b S2 — ping loss | **supported** | −0.0337 ± 0.019 |
| H1 S3 | inconclusive | +0.095 ± 0.198 Mbit/s |
| H1b S3 | **contradicted** | +0.0101 ± 0.0087 |
| H2 S4 — exposure | not confirmed | −0.058 ± 0.111 |
| H3 S6/S7 — stability | **supported** | −523 ± 233 / −622 ± 212 reroutes/min |
| H3b — recovery | inconclusive | no post-event goodput gain |
| H4 S11 — feedback efficiency | **not supported** | +24.7 ± 131 ms RTT p95; flow check 2/3 fail |
| H4b S10/S11 — feedback safety | **supported** | 0 legitimate-host mitigations |
| H5 S4 — targeted mitigation | **not confirmed** | 0.512 ± 2.17 (old 4.06 ± 1.96) |
| H6 S1/S2/S4 — control | **supported** | 70/105/72 ms p95 |
| H6 S12 — scale | **failed** | 1066.6 ± 226.9 ms p95 |
| A2 S6 — learned detector | **supported** | B5-LGBM 0 vs B5 50.7 FP source-s |
| A2 S4 | inconclusive | 0 ± 0 |
| A1 S2 — LP vs greedy | inconclusive | −0.843 ± 1.68 Mbit/s |

Other clean findings:

- **S9**: B2/B4 reach about 34.5 Mbit/s vs ECMP 21.3.
- **S4 B3**: 126 false-positive source-seconds, precision 0.44.
- **S4 B4/B5/B5-LGBM/B6**: 0/0/0/4 false positives; detect 3.5-4.3 s;
  mitigation 6.6-7.5 s; goodput ~12 Mbit/s.
- **S3**: B4 195, B5 193, B5-LGBM 0 false-positive source-seconds.
- **S5 low-rate**: unstable; B5 no measurable detection, B3 51.9 ± 195 s,
  B5-LGBM 4.17 ± 10.35 s; cycle p95 ~7 s.
- **New vs old model on 4 held-out S4 runs**: detection 2.18 vs 3.59 s;
  mitigation 4.80 vs 6.83 s; false positives 43.25 vs 18.50 source-seconds.
  Faster but noisier, concentrated on B3/B4.

## 3. Old feedback run vs clean feedback run

The old run that motivated the feedback correction was the `results_after_run`
overnight campaign (old model, seeds 1-3). It had **no feedback activation**:
`fb_u=0`, and B6 moved less traffic than B5.

S11 share of legitimate flow-seconds on `s2-s6`, before → after the netem event:

| Run | B5 | B6 | B6 vs B5 after |
|---|---|---|---|
| Old, seeds 1-3 | 0.815 → 0.687 (−15.7%) | 0.789 → 0.702 (−11.0%) | +0.016 worse |
| Clean, seeds 4-6 | 0.658 → 0.547 (−17.0%) | 0.681 → 0.483 (−29.1%) | −0.064 better |

Clean B6 beat B5 on **2/3 seeds** (seed4 and seed6; seed5 failed). Clean
feedback activated in **36/125, 56/126, 62/126** cycles. Old feedback had
**0** degraded cycles.

But RTT p95 did not improve:

| Run | B5 RTT p95 | B6 RTT p95 | B6 − B5 |
|---|---:|---:|---:|
| Old | 152.5 ms | 151.5 ms | −1.0 ms |
| Clean | 118.4 ms | 143.1 ms | +24.7 ± 131 ms |

The old-vs-clean comparison is **confounded**: old model + seeds 1-3 vs new
model + seeds 4-6. It cannot isolate the feedback correction.

## 4. Controlled A/B design

Same model, same topology (t1), same scenario (S11), same seeds (4-6), same
duration (100 s), event at 40 s. Only feedback logic differs.

| Arm | Configuration | Meaning |
|---|---|---|
| **B5** | `feedback: false` | no-feedback control |
| **B6 legacy** | `--set feedback.legacy_logic=true` | old p95 + static predictor + current-util gate + `min(n)` agreement |
| **B6 static** | `--set feedback.queue_pkt_bytes=0` | current code, but no queue-aware prediction |
| **B6 queue** | default | current p50 + queue-aware prediction + absolute agreement |

`B6 legacy` is the closest reproduction of the old code. `B6 static` isolates
only the queue-aware prediction. `B6 queue` is the current clean-campaign
logic.

Commands:

```bash
SEEDS="4 5 6" bash tools/run_ab_feedback.sh
SEEDS="4 5 6" bash tools/run_ab_legacy.sh
python3 tools/analyze_ab_feedback.py results_ab 4,5,6
```

## 5. A/B results (means over seeds 4-6)

| Arm | share before → after | drop | RTT p95 | reroutes/min | cycle p95 | fb degraded cycles |
|---|---|---|---:|---:|---:|---:|
| B5 | 0.632 → 0.336 | 46.8% | 68.4 ms | 13.0 | 15.8 ms | 0 |
| B6 legacy | 0.669 → 0.267 | 60.1% | 86.2 ms | 11.0 | 62.3 ms | 47.7 |
| B6 static | 0.644 → 0.348 | 46.0% | 145.0 ms | 9.2 | 71.6 ms | 56.0 |
| B6 queue | 0.675 → 0.369 | 44.7% | 105.1 ms | 11.4 | 99.5 ms | 43.0 |

Per-seed share after the event:

| Seed | B5 | B6 legacy | B6 static | B6 queue |
|---|---:|---:|---:|---:|
| 4 | 0.33 | **0.28** | 0.31 | 0.32 |
| 5 | 0.38 | **0.31** | 0.37 | 0.30 |
| 6 | 0.30 | **0.21** | 0.36 | 0.49 |

Key observations:

- **Legacy moved more traffic off s2-s6** than the current queue-aware logic,
  but had higher RTT p95 than B5.
- **Current queue-aware did not beat B5 on average**; it was worse on seed6
  and had the highest control-cycle cost.
- **Static predictor was the worst on RTT** and did not improve flow movement.
- Goodput was essentially unchanged (~8.0 Mbit/s) in all arms.
- Feedback increased control-cycle p95 from **15.8 ms** (B5) to **62-100 ms**
  (B6 arms), still below 1 s but 4-6× more expensive.

## 6. Why feedback does not help: evidence

### 6.1 B5 already adapts without feedback

B5 is not a passive baseline. After the netem event, B5 reroutes on its own.
In the A/B, B5 dropped s2-s6 share by **44-51%**. B6 cannot show a benefit if
the no-feedback control already solves most of the problem.

### 6.2 Feedback is late

The netem event is at **40 s**. First feedback degradation appears at:

| Arm | seed4 | seed5 | seed6 |
|---|---:|---:|---:|
| B6 legacy | none | 49.3 s | 59.7 s |
| B6 static | 63.1 s | 74.5 s | 69.6 s |
| B6 queue | none | 65.1 s | 54.6 s |

Feedback starts **9-35 s after** the event, after B5 has already moved. The
agent window is 5 s, confirmation is 2-3 windows, and reports arrive every
5 s. This is structurally late for a fast QoS fault.

### 6.3 Feedback often blames the wrong path

The netem fault is on `s2-s6`. Feedback is path-level: a high RTT on a pair is
attributed to every link on that pair's path. After rerouting, the alternate
path `s1-s4-s5-s6` carries traffic and its queueing inflates RTT, so feedback
blames `s1-s4`, `s4-s5`, `s5-s6` instead of `s2-s6`.

Degraded-link cycle counts:

| Arm / seed | degraded cycles | s2-s6 blamed | alternate path blamed |
|---|---:|---:|---:|
| legacy seed4 | 0 | 0 | 0 |
| legacy seed5 | 77 | 72 | 68 |
| legacy seed6 | 66 | 41 | 66 |
| static seed4 | 62 | 3 | 59 |
| static seed5 | 50 | 45 | 5 |
| static seed6 | 56 | 0 | 56 |
| queue seed4 | 0 | 0 | 0 |
| queue seed5 | 61 | 0 | 61 |
| queue seed6 | 68 | 63 | 5 |

This is the known **P16** attribution problem: path-level RTT excess is added
to every link of the path, and a link can be blamed because it is downstream
of congestion rather than because it is faulty.

### 6.4 Queue-aware prediction can absorb the fault

With `queue_pkt_bytes=1500`, the predictor can explain the +30 ms netem delay
as queueing, so `fb_u` stays zero. In A/B queue seed4 there was **no feedback
activation at all**, while the static arm activated 62 cycles. Conversely,
the static predictor overfires on alternate-path queueing. Neither arm is
robust: the current correction trades false positives for false negatives.

### 6.5 Correct blame is not enough

Even when feedback blames `s2-s6` (clean B6, A/B queue seed6), B6 does not
reliably beat B5. Raising `fb_u` changes the cost, but the optimizer/guard may
already have moved the flow, may move it back, or may choose a longer path
that increases RTT. Feedback uncertainty and routing action are not aligned.

### 6.6 B6 keeps traffic on the degraded link early

Mean s2-s6 share in 5-s bins around the event:

| Arm | 30-40 | 40-45 | 45-50 | 50-55 | 55-60 | 60-70 |
|---|---:|---:|---:|---:|---:|---:|
| B5 | 0.628 | 0.542 | 0.567 | 0.608 | 0.567 | 0.420 |
| B6 legacy | 0.662 | 0.829 | 0.750 | 0.658 | 0.562 | 0.425 |
| B6 queue | 0.730 | 0.877 | 0.825 | 0.604 | 0.533 | 0.440 |

B6 arms actually keep **more** traffic on s2-s6 in the first 10 s after the
event, then drop later. This is consistent with the higher RTT p95: feedback
acts late and may delay the useful reroute.

### 6.7 Run-to-run variance is large

The seed-5 replicate reversed the first result:

| Seed 5 run | B5 share | B6 queue share | B5 RTT p95 | B6 queue RTT p95 |
|---|---:|---:|---:|---:|
| first | 0.38 | 0.30 | 60.5 ms | 107.4 ms |
| replicate | 0.36 | **0.26** | 162.8 ms | **61.4 ms** |

The B5 control itself varied from 60.5 to 162.8 ms RTT p95 on the same seed.
Three seeds and one run per arm are not enough to establish a feedback effect.

## 7. Interpretation

### What the results support

- The feedback correction fixed the old **activation** failure: `fb_u` is no
  longer permanently zero.
- H4b (safety) remains supported: no legitimate host was mitigated.
- Feedback is **not** shown to improve RTT or robustly beat the no-feedback
  control. H4 efficacy remains unsupported.
- The current queue-aware correction is not clearly better than the legacy
  logic; on this A/B it moved less traffic and cost more control time.
- The dominant blockers are: late detection, wrong-path attribution, and a
  no-feedback control that already adapts.

### What not to claim

- Do not claim B6 lowers RTT p95.
- Do not claim the feedback correction improves S11 flow movement; the A/B is
  mixed and seed-dependent.
- Do not claim the old result (B6 worse than B5) is fixed; it is not stable.
- Do not treat the A/B as a full replacement for the clean campaign; it is a
  focused 3-seed experiment with one replicate.

### Recommended next steps

1. **Repeat the A/B at least 5-10 times per seed/arm** to estimate variance
   before tuning anything.
2. **Add per-link delay/queue telemetry** or path-level fault localization so
   feedback does not blame the alternate path.
3. **Separate fault detection from congestion detection**: require a delay
   step that queue-aware prediction cannot absorb, or compare forward/reverse
   paths.
4. **Coordinate feedback with the optimizer**: if B5 already reroutes, do not
   raise `fb_u` on the new path; freeze feedback during the reroute settling
   window.
5. **Test on a topology with no alternate path** to isolate whether feedback
   can help when rerouting is impossible; S11 currently has a strong
   no-feedback alternative.
6. **Keep H4b as the safe claim** and present H4 as an open negative result.

## 8. Reproduction and file map

- `results_clean/` — 204 clean runs, seeds 4-6.
- `results_ab/` — B5, B6 legacy, B6 static, B6 queue (seeds 4-6).
- `results_ab_rep2/` — seed-5 replicate.
- `figures_clean/`, `figures_aa/`, `figures_nogit/` — generated figures.
- `models/` — learned RTT and detector artifacts.
- `tools/run_ab_feedback.sh`, `tools/run_ab_legacy.sh`,
  `tools/analyze_ab_feedback.py` — A/B reproduction.
- `docs/audit/09_FINAL_COMPARISON.md` — detailed clean results.
- `docs/audit/08_EVALUATION_LEAKAGE.md` — validity/leakage history.
- `docs/tude_scientifique_routage_sdn_adaptatif_multi_chemins.md` — scientific
  doc, section XV.

Raw `results_rerun_full/nogit/` is intentionally not committed: it is 1.2 GB
and contains individual files above GitHub's 100 MB limit. Its summary is in
`09_FINAL_COMPARISON.md`; the tracked `aa381ce` and `results_after_run` sets
remain in history.

## 9. One-paragraph conclusion

The clean campaign confirms multipath gains in S2, B4 stability in S6/S7,
feedback safety, small-topology control cost, and a targeted learned-detector
benefit in S6. It does not confirm H2, H4 efficacy, or H5, and it invalidates
H6 at S12 scale. The feedback A/B shows why H4 remains open: the no-feedback
control already reroutes, feedback activates late, it often blames the
alternate path rather than the netem link, queue-aware prediction can absorb
the fault, and the run-to-run variance is large. The correction improved
activation, not efficacy.
