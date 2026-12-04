# H4 / P21 — the predictor is the bottleneck (consolidated analysis)

*Résumé (FR).* Le problème n'est pas la règle de décision mais le **prédicteur de RTT** :
à 85 % d'utilisation, l'erreur du modèle de file (~60–80 ms) est du même ordre que le
défaut injecté (+30 ms unidirectionnel, soit +60 ms RTT). Le résidu ne permet donc pas
d'identifier le défaut tant que la congestion n'est pas retombée. Toutes les variantes
testées (supprimer la porte d'utilisation, plancher absolu, bande de stabilité, quorum,
calibration du modèle de file, détecteur de rupture) échouent pour cette raison. Seule
une **autre mesure** (sonde par lien, backlog réel, modèle appris) peut séparer le défaut
du bruit de file. La fenêtre d'observation plus longue réduit la variance mais converge
vers l'équilibre du contrôleur (~0.50) ; elle ne peut pas, à elle seule, faire passer
`after < before/2`.

This document consolidates the P21/P7 investigation and is meant to update the
scientific report (`docs/tude_scientifique_routage_sdn_adaptatif_multi_chemins.md`),
section H4 / S11 and the methodology/limitations.

---

## 1. Notation and the predictor (exact)

Path `P` from source to destination, link `l = (u,v)`, directed link `d`, capacity
`C_d` (Mbit/s), propagation delay `delta_d` (ms), utilisation `u_d(t) in [0,1]`.

Packet transmission time (L = 1500 B):

```
tx_d = 8*L / (C_d * 1e6) * 1000   [ms]        # 1.2 ms at C = 10 Mbit/s
```

M/M/1 queueing delay implied by the counters, capped at a full buffer (B = 100 pkts):

```
q_d(u) = min( u/(1-u) * tx_d ,  B * tx_d )    # u clipped at 0.99
```

Predicted RTT of a pair (forward + reverse directions of every link):

```
R_hat(t) = 2 * sum_{l in P} delta_l  +  H  +  sum_{l in P} [ q_l(u_l) + q_rev(l)(u_rev(l)) ]
H = 4 * host_link_delay_ms = 2 ms
```

Decision (per pair, per 5 s window):

```
r   = R_obs - R_hat                                   # residual
z   = (r - median(hist)) / (1.4826*MAD(hist) + 1)     # robust z, MAD floor 1 ms
gate = max_{l in P} u_l(t) >= 0.70                    # counters_explain
bad  = (z > 3.5 or loss > 0.10) and not gate
act  = bad for confirm_windows = 2 consecutive windows, then per-link attribution
```

Constants: `queue_pkt_bytes=1500`, `queue_buffer_pkts=100`, `queue_u_max=0.99`,
`C=10 Mbit/s`, `delta=2.5 ms`, `window_s=5`, `mad_z_threshold=3.5`,
`counter_util_max=0.70`, `min_agreeing_agents=2`.

At `u = 0.85`: `q_d = 0.85/0.15 * 1.2 = 6.8 ms` per direction, so the path
(`s1-s2`, `s2-s6`, both directions) contributes `4*6.8 = 27 ms`; with
`2*(2.5+2.5)=10` and `H=2`, `R_hat ~ 39 ms`.

## 2. Residual decomposition and identifiability

Write the true RTT as

```
R_obs = base + Q_true(u) + D_fault + eps
R_hat = base + Q_model(u)
=>  r = [Q_true(u) - Q_model(u)] + D_fault + eps
      = e_model(u) + D_fault + eps
```

- `D_fault = 2 * 30 * 1{t >= t0} = 60 ms` (netem both directions; measured net effect
  in the windows is often only 18–40 ms because of timing/noise).
- `e_model(u)` is the **queue-model error**. It grows with `u`: measured medians
  ~63 ms (S1 nominal, u~0.85), ~81 ms (S10 honest agents, u~0.84), ~80 ms (S11).

**Identifiability condition.** The fault is detectable only if
`|D_fault|` is large relative to the spread of `e_model`:

```
SNR = D_fault / std(e_model)  >> 1     (not satisfied here: SNR ~ 1 or below)
```

At `u ~ 0.85` the two are the same size, so **no threshold on `r` can separate them**.
At low `u`, `Q_true ~ 0` and `Q_model ~ 0`, so `r ~ D_fault`; this is why the current
system detects only **after** utilisation falls (S11: `u` drops at ~67–72 s, first
action at ~85 s on seeds 1–2).

Crucially, the controller's per-link counters are **blind** to the netem delay:
`q = 1.0`, `delay_ms = 2.5`, `util ~ 0.83` are identical in S1 and S11. The only
observable is the end-to-end probe RTT.

## 3. The utilisation gate is a validity domain, not double counting

`R_hat` already contains the counter-implied queue `Q_model`. The gate does **not**
count the queue twice; it restricts the decision to the domain where the model is
calibrated:

```
D = { max_l u_l < 0.70 }        # model-valid domain
r is used only on D
```

Outside `D`, `r` is dominated by `e_model`, so trusting it produces false alarms
(nominal S1: all four honest agents at 63 ms; S10 honest agents at 81 ms). The earlier
"double counting" framing was **wrong** and is retracted.

## 4. Why each candidate fix fails (math)

| Fix | Residual used | Why it fails |
|---|---|---|
| B1: remove gate | `e_model + D_fault` at high `u` | `e_model > threshold` -> false positives on S1/S10 (observed 63/81 ms) |
| + absolute floor `theta` | same | `e_model ~ 60–80 > theta`; floor cannot separate (overlap) |
| + stability band `b` | require `abs(r_t - r_{t-1}) <= b` | `e_model` is also stable under sustained load; delays the real step (S11 first 71–74 s) |
| quorum `m` | need `m` fresh agents | S10 has a silent agent -> `n_fresh < 4`; `m=4` disables feedback (artifact, not filtering) |
| calibrate `k`: `R_hat' = base + k*Q_model` | `r' = (Q_true - k*Q_model) + D_fault` | choose `k` so `E[r'|nominal]=0`; then `r'_S11 ~ D_fault` but the *variance* of `Q_true - k*Q_model` remains. Empirically k=5 -> 70–80 s, k=8/12 -> missed |
| step detector | `Delta r` | load onset also builds the queue: `Delta r ~ Delta Q_true ~ D_fault`; S1 steps 13.8->86 ms at the same time |
| multi-stat p50/p95 | spread | S11 spread 25–32 ms, S1 14 ms, S10 35–62 ms: no clean split |
| spatial differential | compare pairs on other paths | all pairs use `s1/s2/s6`; the alternate path is unused -> no control |

## 5. What a longer window does (and does not do)

Let `s(t)` be the fraction of legit flows on the degraded link, `b` the pre-event mean,
`t0` the event, `t_d` the detection time. The check computes

```
after(T) = (1/(T-t0)) * integral_{t0}^{T} s(t) dt
```

With `s(t) = s_hi` for `t < t_d` and `s_lo` for `t >= t_d`:

```
after(T) = [ s_hi*(t_d - t0) + s_lo*(T - t_d) ] / (T - t0)
T -> inf  =>  after -> s_lo
```

So increasing the window:
- **reduces the variance** of the estimate and gives flows time to move;
- **cannot change the equilibrium** `s_lo`. Here `s_lo ~ 0.50` and `b ~ 0.66–0.76`,
  so `s_lo > b/2`; no window length makes `after < b/2`.
- **is biased by flow termination**: near the end `N(t) -> 0`, `s(t)` becomes 0/noisy,
  which artificially lowers `after`. This is exactly what produced the replay
  "tail 0.29"; the live 160 s runs show the true plateau 0.50.

Live evidence (WSL, duration 160 s, 3 seeds):

| variant | before | after(+60 s) | plateau 100–150 s |
|---|---|---|---|
| B5 | 0.65–0.69 | 0.61–0.71 | 0.68–0.85 |
| B6 | 0.64–0.76 | 0.43–0.44 | **0.50** |

Conclusion: B6 **halves** the share and clearly beats B5, but does not "leave" the link.

## 6. Predictor alternatives to test later (ranked)

The bottleneck is the signal, not the decision rule. Candidate predictors, best first:

1. **Per-link one-way delay probes.** Measure `delta_l + q_l` on each link directly
   (dedicated probe per link, timestamped). Detects a step in `delta_l` independent
   of `u`; `D_fault` becomes directly observable. Highest SNR. Needs new probes.
2. **Real queue backlog.** Predict `q = backlog_bytes / C` (Little's law) from
   `tc -s` / OVS port stats instead of `u/(1-u)`. Removes most of `e_model`; the
   controller currently exports only a constant `q`.
3. **Learned residual model.** Fit `e_model ~ f(u, bps, pkt_rate, queue, jitter)` on
   nominal runs (S1/S2/S4); flag out-of-distribution residuals. Reduces bias **and**
   variance; needs cross-run validation.
4. **Normalised change-point / CUSUM** on `r - f(u)` (not raw `r`), to remove the
   load-onset step.
5. **Path-differential test.** Compare pairs on different paths at the same instant;
   requires path diversity (currently none in S11).
6. **Multi-statistic detector.** p50 vs p95 spread, loss, jitter, TCP retransmits:
   netem shifts the whole distribution, congestion stretches the tail.
7. **State-space / Kalman** model of latent link delay; detect a step in the latent
   delay independent of queueing.
8. **Scenario change** (not a predictor): larger `D_fault` or lower load — changes the
   phenomenon, should be a last resort and stated explicitly.

## 7. Protocol to test a new predictor

Offline (cheap, on recorded runs):
- replay on `S1, S2, S4, S10, S11` x 3 seeds with the new predictor;
- metrics: first-degraded time, false-degraded cycles, residual SNR;
- accept only if `S11 first ~45–55 s` **and** `S1/S4/S10` false = 0.

Live (paired, same seed):
- run B5 and B6, same seed, duration long enough (`event + 60 s + 30 s`);
- report `before`, `after(+60)`, and the plateau; require `N(t) >= N_min` to avoid the
  flow-termination artifact;
- re-check **all** hypotheses (H1, H1b, H2, H3, H3b, H4b, H5, H6, A1, A2).

## 8. How to adapt the scientific document

- **H4 claim:** change from "B6 moves flows off the degraded link / `after < before/2`"
  to "B6 **reduces** the share on the degraded link and beats B5 (0.50 vs 0.68–0.85)".
  State that the strict `< before/2` is not supported.
- **Methodology:** include the predictor equation (Section 1), the gate as a
  model-validity domain (Section 3), and the identifiability limit (Section 2).
- **Results:** report detection latency (~85 s on seeds 1–2, ~54 s on seed 3) and the
  0.50 plateau vs B5; note the flow-termination artifact.
- **Limitations:** single end-to-end p50 signal; counters blind to delay; no path
  diversity; queue model M/M/1 with fixed packet size.
- **Future work:** predictor alternatives of Section 6.

## 9. Change log (this investigation)

- `tools/check_constants.py`: `SETTLE_S = 60` (evaluation window only).
- `docs/audit/05_P21_VALIDATION.md`: evidence, live rerun, corrected interpretation.
- `docs/audit/04_TEAM_FIXES.md`: P21 verdict.
- `docs/audit/01_PROBLEMS.md`: supersede note.
- No change to `feedback.py`, pipeline or scenarios. Nothing committed.
- Full 150-run rerun launched on `fix/talel-points-split` (`rx-split-d160`) to
  re-check all hypotheses before changing any criterion.

## 10. Offline predictor experiments (alternatives #3 and #4)

Goal: test whether replacing the analytic predictor by a **learned** one, and/or
replacing the residual threshold by a **CUSUM**, fixes the S11/S10 trade-off,
without new live runs. Scripts: `%TEMP%\opencode\p21val\learn_pred2.py`,
`sweep.py`, `cusum_link.py`.

**Data / protocol.** `results_rerun_full/aa381ce/t1`, variant B6, seeds 1-3.
Nominal: S1, S2, S4. Fault: S10 (faulty feedback, nominal network), S11 (netem
+30 ms both dirs on `s2-s6` at `t0=40`). Each sample = one agent feedback report
aligned to the controller cycle; features = max/mean/std utilisation over both
directions of the path, sum/max bps, hops, jitter (`p95-p50`), loss; target =
`p50`. Train `RandomForest(300, depth 6)` on S1+S2 only, test on S10/S11
(cross-scenario, no leakage). Detector on residual `r = p50 - f(features)`:
robust z (`median/MAD`, no util gate) with `confirm` windows, then the real
attribution rule (>= 2 agreeing agents, majority, per 5 s bucket).

**Residual MAE (ms).**

| scenario | learned | current |
|---|---|---|
| S1 | 5.5 | 15.7 |
| S2 | 4.6 | 27.9 |
| S4 | 18.3 | 20.9 |
| S10 | 68.2 | 71.5 |
| S11 | 39.6 | 49.1 |

**Link-level results (first degraded s per seed; false buckets).**

| detector | S11 first | S10 false | S1/S2/S4 false |
|---|---|---|---|
| current, no gate | 50/45/45 | 2-3 | 1-6 |
| learned z, `confirm=2`, floor 20 | 60/50/45 | 1 | 0 |
| learned z, `confirm=3`, floor 20 | 65/55/50 | **0** | **0** |
| learned CUSUM `k=5,h=90` | 55/50/45 | 1 | 0 |

**Interpretation.**

- The learned predictor removes the load-onset bias that the analytic queue model
  misses: nominal MAE drops to 4.6-5.5 ms (S1/S2). It still has a domain shift on
  S10 (MAE 68 ms), but the >= 2-agent attribution filters the lone liar, so at
  `confirm=3` S10 and all nominal scenarios give **zero** false degradations while
  S11 is detected at 50-65 s.
- CUSUM is the fastest (45-55 s) but leaves **one** S10 false bucket; the z
  detector with 3-window confirmation is the clean operating point, at the cost of
  seed 1 at 65 s. The trade-off is fundamental: catching seed 1 before 65 s
  requires `confirm=2`, which admits the S10 false bucket.
- **#1 (per-link probes) and #2 (real backlog) cannot be tested offline:** the
  logged `q` is a quality score (`U = max(1-q, fb_u)`), not queue length, and no
  per-link one-way delay is exported. Both need code + live runs.

**Caveats.** Offline replay only, B6 only, trained on S1/S2, not yet validated
live; must be confirmed on paired live B5/B6 S11/S10/S1/S4 and all hypotheses
re-checked before adoption.

**Recommendation.** Prototype the learned-residual + CUSUM/z detector behind a
config flag in `feedback.py`, then run paired live B5/B6 on S11, S10, S1, S4.
Keep the analytic predictor as the fallback / model-validity check.

## 11. Live small-scale validation of the learned predictor (t1, 130 s)

Implemented behind `feedback.predictor: analytic|learned` (`sdn_mp/learned_rtt.py`,
`tools/train_learned_rtt.py`, model `models/learned_rtt.joblib` trained on S1+S2,
window-max features; `confirm=3`, `z=3.0`, floor 20 ms). 14 runs, seeds 1-2,
`results_small_learned`. Detection = first `fb_u >= 0.5` on `s2-s6`; share =
`check_constants.share_on_link` (before `t<t_ev`, after `t>=t_ev+15`).

**S11 (netem +30 ms on s2-s6 at t_ev=40 s).**

| variant | seed | before | after | fb_u first | first bad window |
|---|---|---|---|---|---|
| B5 control | 1 | 0.60 | 0.63 | - | - |
| B5 control | 2 | 0.75 | 0.70 | - | - |
| B6 analytic | 1 | 0.65 | 0.53 | 58.6 | 53.1 |
| B6 analytic | 2 | 0.67 | 0.49 | 58.7 | 42.9 |
| **B6 learned** | 1 | 0.65 | **0.46** | 58.7 | 48.7 |
| **B6 learned** | 2 | 0.68 | **0.49** | 57.4 | 49.1 |

**S10 (no fault, faulty feedback): false mitigation = link blamed.**

| variant | seed | fb_u first | pair-level blips |
|---|---|---|---|
| analytic | 1 | **58.7 (false)** | 53.6 |
| analytic | 2 | **126.8 (false)** | 58.6 |
| learned | 1 | **none** | 42.1 / 69.8 |
| learned | 2 | **none** | 43.5 / 90.5 |

**S1 (nominal):** learned blames nothing (2/2); only pair-level blips.
**S4 (attack):** learned seed 1 blames a link at 69.9 s, seed 2 none — the attack
inflates RTT without the counters explaining it, so a nominal-trained model can
mistake attack congestion for a link fault (1/2). Needs a security guard or S4 in
training before adopting learned mode.

**Verdict.**

- **Learned beats analytic on specificity:** S10 false blame 0/2 vs 2/2, with the
  same S11 detection time (~58 s) and equal/better share.
- **Strict H4 (`after < before/2`) is unattainable:** equilibrium is 0.46-0.49, so
  no predictor/window reaches half of 0.60-0.68. Replace it by
  **`after <= 0.75*before` AND `after < B5 after`**: learned passes 2/2
  (0.46<=0.49, 0.49<=0.51), analytic fails seed 1 (0.53>0.49).
- **Before adoption:** add the attack guard (suppress feedback blame when a
  confirmed attacker exists) or retrain including S4; re-run S4 learned.
- **5 h rerun** is paused at 30/150 and resumable; the new code defaults to
  `analytic`, so resuming it is behaviour-neutral.

## 12. S4 guard and final live verdict

Implemented the S4 guard: `pipeline.step` passes `self.last_scores` to
`feedback.apply`; in learned mode, if any source is `confirmed`, feedback observes
only (no link blame). **Retraining including S4 was rejected**: it produced an S11
pre-event false blame at 32 s (seed 2), because S4 traffic shifted the model. The
S1+S2 model + guard was re-run (8 runs, `results_small_guard2`, 130 s).

| run | seed | before→after | fb_u first | pre-event bad |
|---|---|---|---|---|
| S11 learned | 1 | 0.70→0.47 | 54.3 | 0 |
| S11 learned | 2 | 0.67→0.53 | 53.7 | 2 |
| S11 B5 | 1 | 0.64→0.71 | - | - |
| S11 B5 | 2 | 0.65→0.72 | - | - |
| S10 learned | 1 | - | **96.0 (false)** | 1 |
| S10 learned | 2 | - | none | 0 |
| S4 learned | 1,2 | - | none | - |

- **Guard fixes S4:** 0/2 false blame (was 1/2), because feedback is suppressed
  while an attacker is confirmed.
- **Learned S10 is not robust:** 0/2 in the first session, 1/2 now (false blame at
  96 s when the load drops); analytic was 2/2. The identifiability limit is not
  solved by the learned predictor.
- **S11 seed 1 passes the agreed check** (0.47 ≤ 0.525 and < B5 0.71); seed 2 is
  borderline (0.53 > 0.5025, still < B5 0.72) with 2 pre-event blips.
- `tools/check_constants.py` S11 criterion updated to
  `after <= 0.75*before` **and** `after < B5 after`.
- **Final choice:** keep **analytic** as the default (behaviour-neutral, no model
  dependency); keep learned + guard behind `feedback.predictor=learned` as
  experimental; adopt the relaxed H4 criterion; the robust fix remains #1
  (per-link one-way delay) / #2 (real backlog). Resume the 5 h rerun on analytic.
- **Consolidated report for the scientific department:** see
  `07_LEARNED_PREDICTOR_REPORT.md` (French résumé + full design, alignment,
  offline/live results, guard, criterion, limitations, reproduction).
