# Feedback B6 / scenario S11 — deep dive

Goal of H4: under a hidden QoS fault (S11: `tc netem +30 ms` one-way on link `s2-s6`), B6
(end-to-end feedback) should lower RTT p95 versus B5 (no feedback). Recorded result: H4
inconclusive. This note records **why**, the simulations, and the design chosen.

## 1. Ground truth from the recorded runs
Direct read of logged `state["links"][*]["fb_u"]` (t1, B6, seed1):

| Scenario | cycles | cycles with `fb_u>0` | max `fb_u` | per-pair `degraded` records |
|---|---|---|---|---|
| S1  | 138 | 0 | 0.00 | 0 |
| S2  | 136 | 0 | 0.00 | 0 |
| S4  | 138 | 0 | 0.00 | 0 |
| S8  | 138 | 0 | 0.00 | 0 |
| S10 | 138 | 0 | 0.00 | 7 |
| S11 | 138 | 0 | 0.00 | 8 |

⇒ **`fb_u` was never raised**, so B6 behaved like B5. H4 is inconclusive for a mechanistic
reason. (An earlier note claiming S1=77/S8=196 was wrong; corrected here.)

## 2. Root causes
1. **MAD dilution.** `z = (res − median)/(1.4826·MAD + floor)`. Normal bufferbloat makes the
   residual itself vary by tens of ms, so the MAD is large and a +60 ms step gives z≈2.5 < 3.5.
2. **Static prediction.** `predicted = 2·Σ delay_ms + host_ms` (≈12 ms on T1) ignores queueing.
   Observed p95 is 60–160 ms, so the residual is dominated by ordinary queueing, not by netem.
3. **Counters gate.** `counters_explain = max(util along path) ≥ 0.7`. In S11 this is true only
   **8.7 %** of the time (util p50 = 0.43, p90 = 0.66), so this gate was *not* the main blocker
   in S11 (it is in S2/S4). It still matters for S2/S4 where util is high.
4. **Majority rule.** Link decision used `len(bad) ≥ min(min_agreeing_agents, n)`: when only one
   agent crossed a link, a single (possibly lying) agent could flip it.

## 3. Signals measured on the logs
Excess = `residual − median(history)` per pair (ms), across "ok" records:

| Scenario | n | p50 | p90 | p95 | max | %>20 | %>50 | %>60 |
|---|---|---|---|---|---|---|---|---|
| S1  | 92 | 0.0 | 42.7 | 45.7 | 50.8 | 23 % | 2 % | 0 % |
| S2  | 92 | 0.0 | 114.1 | 124.4 | 141.1 | 37 % | 30 % | 30 % |
| S4  | 92 | 13.4 | 133.9 | 140.7 | 150.4 | 45 % | 36 % | 27 % |
| S8  | 92 | −10.9 | 58.4 | 71.1 | 127.7 | 13 % | 13 % | 9 % |
| S10 | 76 | 10.4 | 158.9 | 533.4 | 1107.6 | 43 % | 26 % | 21 % |
| S11 | 92 | 6.2 | 83.9 | 89.5 | 109.7 | 46 % | 35 % | 22 % |

Utilisation / counters gate:

| Scenario | counters_explain | util p50 | util p90 | rtt95 p50 | tail (p95−p50) p50 |
|---|---|---|---|---|---|
| S2  | 52.2 % | 0.77 | 0.98 | 126.2 | 65.5 |
| S4  | 47.8 % | 0.70 | 0.98 | 101.4 | 55.1 |
| S11 | 8.7 %  | 0.43 | 0.66 | 102.5 | 49.2 |

**Conclusion:** an absolute excess alone is not separable (S2/S4 queueing also exceeds 50 ms),
which is why the **path-max counters gate** is kept: S2/S4 are suppressed, S11 (low util) is not.

## 4. Approaches tried (offline replay of recorded states)
Method: re-run the real `sdn_mp.feedback.apply` on every logged `state` (feedback records are
agent inputs; links/flows are logged). Counts = cycles where `fb_u>0`; note `u_decay=0.05`
means one activation persists ~20 cycles, so **cycle counts overstate activation events**.

| Approach | thr | S1 | S2 | S4 | S8 | S10 | S11 | Verdict |
|---|---|---|---|---|---|---|---|---|
| Old logic | 0 | 0 | 0 | 0 | 0 | 0 | 0 | reproduces ground truth |
| Excess, ignore counters | 20 | 75 | 102 | 102 | 55 | 103 | 103 | rejected: fires ~everywhere |
| Excess, path counters gate | 20 | 29 | 0 | 0 | 55 | 87 | 68 | too sensitive |
| same | 40 | 24 | 0 | 0 | 55 | 59 | 21 | S1 fires |
| **same** | **50** | **0** | **0** | **0** | **24** | **49** | **21** | **chosen** |
| same | 60 | 0 | 0 | 0 | 0 | 49 | 21 | loses S8 |
| Link-median excess + per-link util gate | 50 | 23 | 70 | 91 | 61 | 69 | 103 | rejected: over-fires (path excess attributed to low-util links) |

S10 detail at thr=50 (which agents are `degraded`): 6× liar alone, 3× liar + 2 healthy,
2× all four. `fb_u` appears only when ≥2 agents agree, i.e. from **benign queueing** on healthy
agents, not from the liar. Still an open false-positive source (P15).

## 5. Chosen design
In `sdn_mp/feedback.py`:
- `excess = residual − median(history)` (only once `len(history) ≥ min_history`).
- `delay_bad = excess_ms_threshold > 0 and excess > excess_ms_threshold`.
- `bad = (delay_bad or z_bad or loss_bad) and not counters_explain`
  (counters = **max util along the pair's path**, as before).
- History is frozen while `bad` (keeps the pre-degradation baseline).
- Link decision requires an **absolute** `len(bad) ≥ min_agreeing_agents` **and** `2·len(bad) > n`.
- Config: `feedback.excess_ms_threshold: 50.0` (0 disables → old behaviour exactly).

## 6. Open issues (do not forget)
- **P14** predicted RTT ignores bufferbloat → residual noisy. A queue-aware term or the
  `p95−p50` tail shape (netem shifts p50, queueing inflates the tail) may separate better.
- **P15** S10 false positives from benign queueing.
- **P16** a path-level RTT excess is added to every link of the path; attribution is confounded.
- **P7** must validate on a real Mininet rerun (Linux); Windows only allows this offline replay.
- Simulation is an **approximation**: agent reports are re-fed from logs, controller state is
  the logged one; it cannot capture new routing reactions.

## 7. Assumptions (explicit)
- The logged `state["feedback"]` records are the agent reports (inputs), so re-running `apply`
  on logged states is a valid offline test of the *decision logic*.
- `excess_ms_threshold=50` is chosen from this offline study, not tuned on new runs.
- Keeping the path-max counters gate assumes high utilisation already explains RTT; true for
  S2/S4, and S11's low utilisation is why it still triggers there.
- The `min_agreeing_agents` absolute rule is justified by §26 (majority + no single faulty agent).
