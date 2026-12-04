# Learned RTT predictor for B6 feedback — scientific report

**Scope:** H4 / scenario S11 (hidden link degradation), S10 (faulty feedback),
S1/S4 (specificity). **Branch/worktree:** `fix/talel-points-split`, worktree
`rx-split-d160` (uncommitted experiment). **Date:** 2026-12-02.
**Status:** experimental, behind `feedback.predictor`; analytic remains the default.
**Companion docs:** `05_P21_VALIDATION.md`, `06_H4_PREDICTOR_ANALYSIS.md`.

---

## 1. Résumé pour le département scientifique (FR)

Le prédicteur analytique de B6 (`R_hat = 2·Σδ + H + Σ(q+q_rev)`) estime la file
d'attente à partir des compteurs (`u/(1-u)`). Il est **biaisé au début de la
montée en charge** et son erreur de modèle `e_model(u)` atteint 60–80 ms à
`u≈0.85`, soit la même taille que le défaut netem (`D_fault = 60 ms`). Le défaut
n'est donc **pas identifiable** par un simple seuil sur le résidu.

Nous avons remplacé `R_hat` par un modèle **appris** `R_hat = f(util, bps, hops,
jitter, loss)` (RandomForest, 300 arbres, profondeur 6), entraîné hors ligne sur
des runs nominaux S1+S2 et exécuté en ligne avec les mêmes features. Le détecteur
reste un z-score robuste (médiane/MAD) avec `confirm=3`, `z>3`, plancher 20 ms,
puis l'attribution existante (≥2 agents, majorité, aucun agent sain).

Résultats en ligne (t1, 130 s, graines 1–2) :

- **S11** : détection à ~54 s (`fb_u`), part de flux sur `s2-s6` 0.70→0.47
  (graine 1) et 0.67→0.53 (graine 2) ; le contrôle B5 reste à 0.71–0.72.
- **S10** : le prédicteur appris n'est **pas robuste** (0/2 puis 1/2 faux
  blâme) ; l'analytique fait 2/2. Le problème d'identifiabilité n'est pas résolu.
- **S4** : un garde-fou « attaquant confirmé » supprime le faux blâme (0/2).
- **Ré-entraînement avec S4 rejeté** : il provoque un faux positif S11 avant
  l'événement (32 s).

**Décision :** conserver l'analytique par défaut ; garder l'appris + garde-fou
derrière un drapeau ; adopter le critère H4 assoupli
`after ≤ 0.75·before` **et** `after < B5 after` (le `< before/2` strict est
inatteignable, l'équilibre étant ~0.47). Le correctif robuste reste la mesure
directe du délai par lien (#1) ou du backlog réel (#2).

---

## 2. Executive summary (EN)

- The analytic predictor's model error at high utilisation is the same size as
  the injected fault, so no residual threshold can separate S11 from nominal
  congestion. The `u ≥ 0.7` gate is a **model-validity domain**, not double
  counting.
- A learned predictor `R_hat = f(features)` removes the load-onset bias
  (nominal MAE 6.6 / 4.2 ms on S1 / S2 vs 15.7 / 27.9 analytic) but does **not**
  solve the S10 identifiability (honest high-util RTT ≈ fault RTT).
- Offline, a robust-z detector with `confirm=3`, `z>3`, floor 20 ms and the real
  attribution rule gave S11 detection at 50–65 s with **0** false positives on
  S1/S2/S4 and S10.
- Live, the same detector detects S11 at ~54 s and cuts the degraded-link share
  to 0.47–0.53 (B5: 0.71–0.72), but S10 false blame is not robust (1/2) and S11
  seed 2 is borderline. A confirmed-attacker guard removes the S4 false blame.
- H4 must be restated as a ≥25 % share reduction vs before **and** below the B5
  control; strict halving is structurally unreachable.
- Robust next step: per-link one-way delay probes (#1) or real backlog (#2).

---

## 2.1 The problem (full statement)

**Context.** The scientific document makes an H4 claim: with RTT feedback (B6),
the controller should detect a *hidden* degradation on `s2-s6` (netem +30 ms
both directions, no loss, counters unchanged), attribute it to that link, and
move the legitimate flows off it — beating the no-feedback control B5 — without
blaming anything in the nominal (S1), faulty-feedback (S10) or attack (S4)
scenarios.

**What fails.** B6 estimates the path RTT as
`R_hat = 2·Σδ + H + Σ(q + q_rev)` with `q = u/(1-u)·tx`. The residual is

```
r = R_obs − R_hat = e_model(u) + D_fault + ε
```

At `u ≈ 0.85`, `e_model` is 60–80 ms, i.e. the same size as `D_fault = 60 ms`,
and the counters (`q`, `delay_ms`, `util`) are identical in S1 and S11. Hence
the fault is **not identifiable** from `r` with the analytic predictor, and any
threshold either misses S11 or fires on S1/S10/S4. The `u ≥ 0.7` gate only
restricts to the domain where the analytic model is valid.

**Requirements.**

1. Detect S11 within the run using online-only signals (no new telemetry):
   per-link util (both directions), bps, hops, jitter (`p95 − p50`), loss.
2. Reduce the legit share on `s2-s6` below B5 and by a meaningful margin.
3. No false blame in S1 (nominal), S10 (faulty feedback), S4 (attack).
4. Keep the default behaviour unchanged (behaviour-neutral) for the 150-run rerun.
5. State an H4 criterion that is reachable at the controller equilibrium.

**Questions.** Does a learned `R_hat = f(x)` remove `e_model`? Does it generalise
to S10? Which detector and attribution? Which H4 criterion?

---

## 2.2 The solution (delivered)

**Architecture (all online).**

```
report RTT → features x (window util, bps, hops, jitter, loss)
           → R_hat = f(x)            [learned]  or analytic
           → r = R_obs − R_hat
           → z = (r − median) / (1.4826·MAD + 1)
           → bad = (z > 3 and r ≥ 20 ms) or loss > 0.1; confirm = 3
           → attribution (≥2 pairs, strict majority, no healthy pair)
           → confirmed-attacker guard (learned mode)
           → fb_u = 1 on the link → cost reroute
```

The feature vector is shared by `tools/train_learned_rtt.py` (offline) and
`sdn_mp/feedback.py` (online), so alignment cannot drift. The model is a
RandomForest(300, depth 6) trained on `aa381ce` S1+S2 (1218 samples) and shipped
as `models/learned_rtt.joblib`.

**What is delivered.**

| item | status |
|---|---|
| learned predictor + offline model file | implemented, flag-gated |
| online features (util/bps/hops/jitter/loss) | implemented, same definitions offline/live |
| robust-z detector + real attribution | implemented |
| S4 confirmed-attacker guard | implemented, 0/2 false blame |
| H4 criterion `after ≤ 0.75·before` and `< B5 after` | implemented (worktree) |
| analytic default (behaviour-neutral) | preserved |
| robust fix (per-link one-way delay / real backlog) | specified, not implemented |

**What it achieves.**

- S11: detection ~54 s, share 0.70→0.47 (seed 1) and 0.67→0.53 (seed 2); B5
  0.71–0.72.
- S4: no legit blame (0/2) with the guard.
- S1: no blame (2/2).
- S10: **not robust** (0/2 then 1/2); identifiability unresolved.
- Offline: S11 50–65 s, 0 false positives on S1/S2/S4/S10 with `confirm=3`.

**Decision.** Analytic stays the default; learned + guard is experimental
(`feedback.predictor=learned`); H4 is relaxed; the robust fix is #1/#2. This is
the solution we recommend to the scientific department, with S10 reported as a
known identifiability limit rather than hidden.

---

## 3. Problem statement and equations

For a path `P`, link `l`, capacity `C`, utilisation `u_l`, propagation `δ_l`:

```
tx_l   = 8·1500 / (C·1e6)·1000                 # 1.2 ms at 10 Mbit/s
q_l(u) = min( u/(1-u)·tx_l , 100·tx_l )        # M/M/1 queue from counters
R_hat  = 2·Σ_l δ_l + H + Σ_l [ q_l(u_l) + q_rev(l)(u_rev(l)) ]
H      = 2 ms
r      = R_obs − R_hat
```

Decomposition:

```
R_obs = base + Q_true(u) + D_fault + ε
R_hat = base + Q_model(u)
r     = [Q_true − Q_model](u) + D_fault + ε = e_model(u) + D_fault + ε
```

- `D_fault = 2×30 = 60 ms` (netem on `s2-s6`, both directions).
- `e_model(u) ≈ 63 / 81 / 80 ms` at `u≈0.85` for S1 / S10 / S11.
- Identifiability requires `D_fault / std(e_model) >> 1`; here `SNR ≈ 1`.

The counters cannot help: `q`, `delay_ms`, `util` are identical in S1 and S11 —
netem is invisible to them. The `u ≥ 0.7` gate defines the model's validity
domain `D = {max u < 0.7}`.

---

## 4. Why the analytic predictor fails (refuted fixes)

| Fix | Result |
|---|---|
| Remove the gate | `e_model` triggers false positives (S1/S4/S10) |
| Absolute residual floor | `e_model` 60–80 > floor → still overlaps |
| Stability band | `e_model` is also stable under load → delays the step |
| Quorum `m=4` | S10 has a silent agent → `n_fresh < 4` → feedback disabled |
| Calibrate the queue model (`k`) | `k=5` → 70–80 s; `k≥8` misses the fault |
| Step detector | load onset builds the queue (`Δr ≈ D_fault`) → S1 steps too |

Signal overlap: S11 honest 79.6 ≈ S10 honest 81.1 ≈ S1 nominal 62.7 ms. All
pairs share `s1/s2/s6`; there is no spatial control.

---

## 5. Learned predictor design

### 5.1 Features and online availability

Feature vector (fixed order):

```
x = [ max_util, mean_util, util_std, sum_bps, max_bps, hops, jitter, loss ]
```

| feature | definition | live source |
|---|---|---|
| `max/mean/std_util` | utilisation over **both directions** of every path link | `state["links"][lid]["util"]`, window max (see 5.2) |
| `sum/max_bps` | link bit rate over both directions | `state["links"][lid]["bps"]` (current cycle) |
| `hops` | `len(path) − 1` | `state["flows"][...]["path"]` (ICMP flow first) |
| `jitter` | `p95 − p50` of the same report | feedback record |
| `loss` | probe loss in the window | feedback record |

All are available online; no new telemetry is needed.

### 5.2 Training data and feature alignment (critical)

- Data: `results_rerun_full/aa381ce/t1`, variant **B6**, scenarios **S1+S2**,
  seeds 1–3 → **1218 samples**. Held-out for evaluation: S4, S10, S11.
- For each agent feedback report at `t`:
  - align to the controller cycle at/just before `t` (`bisect`);
  - path = the ICMP (`proto==1`) flow of that pair, else any flow;
  - `util` = **max over the report window** `(t − window_s, t + dt]`, fallback to
    the aligned cycle's value — this reproduces live `window_util`;
  - `bps` = aligned cycle's value;
  - `jitter`, `loss` = from the same report; `hops` = path length − 1.
- **Live uses exactly the same definitions**: `feedback.apply` receives the
  current `state` and the report `t_rep`, calls `window_util(..., t_rep)` for
  util, reads `bps` from `state`, and `jitter = p95 − p50`, `loss` from the
  report. The training script (`tools/train_learned_rtt.py`) and the runtime
  (`sdn_mp/feedback.py`) share `sdn_mp/learned_rtt.py:feature_vector`, so the
  feature order and formulas cannot drift.

### 5.3 Model and files

- `RandomForestRegressor(n_estimators=300, max_depth=6, random_state=0)`.
- Saved with `joblib` to `models/learned_rtt.joblib` (trained under WSL,
  scikit-learn 1.9.1, to match the runtime).
- Runtime loads it once per controller, with a fallback to analytic and a printed
  warning in `controller.out` if unavailable.

Shipped-model MAE (ms), WSL training:

| S1 | S2 | S4 | S10 | S11 |
|---|---|---|---|---|
| 6.6 | 4.2 | 17.6 | 67.8 | 41.1 |

(First offline replay model, trained on Windows: S1 5.5, S2 4.6, S4 18.3,
S10 68.2, S11 39.6. The S10 error is a domain shift, not a training bug.)

### 5.4 Detector and attribution

On the learned residual `r = R_obs − f(x)`:

```
z = (r − median(hist)) / (1.4826·MAD(hist) + 1)
bad = (z > 3.0 and r ≥ 20 ms) or loss > 0.1
confirm = 3 consecutive bad windows
```

The util gate is **disabled** in learned mode (the model already uses util).
Attribution is unchanged: a link is blamed only if ≥2 confirmed-bad pairs cross
it, they are a strict majority of the fresh agents crossing it, and no healthy
pair crosses it. `fb_u` then rises on the blamed link and the cost reroutes.

### 5.5 Configuration

```yaml
feedback:
  predictor: analytic            # analytic | learned
  learned_model: models/learned_rtt.joblib
  learned_z: 3.0
  learned_floor_ms: 20.0
  learned_confirm_windows: 3
```

Enable per run: `--set feedback.predictor=learned` (and `--tag learned`).

---

## 6. Offline results (replay on `aa381ce`)

Detector at link level (≥2 agents), first degraded second per seed / false buckets:

| detector | S11 first | S10 false | S1/S2/S4 false |
|---|---|---|---|
| current analytic, no gate | 50/45/45 | 2–3 | 1–6 |
| learned z, confirm=2, floor 20 | 60/50/45 | 1 | 0 |
| **learned z, confirm=3, floor 20** | **65/55/50** | **0** | **0** |
| learned CUSUM k=5, h=90 | 55/50/45 | 1 | 0 |

Interpretation: the learned model removes the load-onset bias; `confirm=3` is the
clean operating point; CUSUM is faster but leaves one S10 false bucket.

---

## 7. Live results — first session (`results_small_learned`, 130 s)

Detection = first `fb_u ≥ 0.5` on `s2-s6`; share = `check_constants.share_on_link`
(before `t<t_ev`, after `t≥t_ev+15`).

**S11** (netem at `t_ev=40 s`):

| variant | seed | before → after | fb_u first | first bad window |
|---|---|---|---|---|
| B5 control | 1 | 0.60 → 0.63 | - | - |
| B5 control | 2 | 0.75 → 0.70 | - | - |
| B6 analytic | 1 | 0.65 → 0.53 | 58.6 | 53.1 |
| B6 analytic | 2 | 0.67 → 0.49 | 58.7 | 42.9 |
| **B6 learned** | 1 | 0.65 → **0.46** | 58.7 | 48.7 |
| **B6 learned** | 2 | 0.68 → **0.49** | 57.4 | 49.1 |

**S10** (no fault; false mitigation = link blamed):

| variant | seed | fb_u first | pair-level blips |
|---|---|---|---|
| analytic | 1 | **58.7 (false)** | 53.6 |
| analytic | 2 | **126.8 (false)** | 58.6 |
| learned | 1 | **none** | 42.1 / 69.8 |
| learned | 2 | **none** | 43.5 / 90.5 |

**S1:** learned blames nothing (2/2). **S4:** learned seed 1 blamed a link at
69.9 s, seed 2 none → attack congestion mistaken for a fault.

---

## 8. S4 guard and the rejected S4 retrain

**Guard (adopted).** Pipeline order is `feedback → detector`, so feedback cannot
see the current scores. `pipeline.step` now passes `self.last_scores` to
`feedback.apply`; in learned mode, if any source is `confirmed`, feedback
observes only (no link blame). This suppresses attack-induced RTT inflation.

**Retrain with S4 (rejected).** Including S4 in training reduced S4 MAE to
4.3 ms but shifted the model: S11 seed 2 produced a **pre-event false blame at
22.3 s (fb_u at 32.2 s)**. Reverted to the S1+S2 model; the guard handles S4.

---

## 9. Live results — guard-only confirmation (`results_small_guard2`, 130 s)

S1+S2 model + confirmed-attacker guard:

| run | seed | before → after | fb_u first | pre-event bad |
|---|---|---|---|---|
| S11 learned | 1 | 0.70 → 0.47 | 54.3 | 0 |
| S11 learned | 2 | 0.67 → 0.53 | 53.7 | 2 |
| S11 B5 | 1 | 0.64 → 0.71 | - | - |
| S11 B5 | 2 | 0.65 → 0.72 | - | - |
| S10 learned | 1 | - | **96.0 (false)** | 1 |
| S10 learned | 2 | - | none | 0 |
| S4 learned | 1,2 | - | none | - |

- **S4 guard works:** 0/2 false blame (was 1/2).
- **S10 learned not robust:** 0/2 in the first session, 1/2 here (false blame at
  96 s when load drops); analytic 2/2. Identifiability is unresolved.
- **S11 seed 1 passes** the agreed check (0.47 ≤ 0.525 and < B5 0.71); seed 2 is
  borderline (0.53 > 0.5025, still < B5 0.72) with 2 pre-event blips.

### 9.1 Raw feedback results (what the feedback module reported)

**S11, learned, seed 1, t ≈ 69 s (after the fault).** All four agent pairs
report `degraded=True`; residual `r = R_obs − f(x)` = 60.2–60.4 ms, robust
`z` = 48.7–52.4; `fb_u(s2-s6) = 1.0`; traffic splits between `s1-s2-s6` and
`s1-s4-s5-s6`. In the nominal phase (t ≈ 17 s) the same pairs show
`R_obs ≈ 12 ms`, `f(x) ≈ 12 ms`, `r ≈ 0.3–0.5 ms`, `z = 0`.

**S10, learned.** Only pair-level blips, never a link blame: liar `10.0.0.1` at
42.1 s and honest `10.0.0.3/4` at 69.8 s (seed 1); 43.5 s / 90.5 s (seed 2);
`fb_u` empty. In the guard session seed 1 produced one false link blame at
96.0 s (load-drop transition), seed 2 none.

**S4, learned + guard.** Pair blips at 33.2 s / 49.4 s (seed 1) and
32.9 s / 37.3 s (seed 2), but the confirmed-attacker guard keeps `fb_u` empty →
no link blamed (0/2).

**S10, analytic (baseline).** Link blamed at 58.7 s (seed 1) and 126.8 s
(seed 2): the false positive the learned model was meant to remove; the learned
model removes it in the first session (0/2) but not reliably (1/2 with guard).

---

## 10. H4 criterion

Strict `after < before/2` is structurally unreachable: the controller equilibrium
is ~0.47, while `before` is 0.60–0.76. Adopted:

```
after ≤ 0.75·before   AND   after < B5_after
```

(worktree `tools/check_constants.py`; the main-tree checker still uses the old
criterion with `SETTLE_S = 60`). Justification:

```
after(T) = [ s_hi·(t_d − t0) + s_lo·(T − t_d) ] / (T − t0)  →  s_lo  as T → ∞
```

A longer window reduces variance and lets flows move, but converges to `s_lo`;
it cannot cross a fixed fraction of `before` if `s_lo` is above it.

Numbers: learned seed 1 0.47 ≤ 0.525 and < 0.71 → PASS; seed 2 0.53 > 0.5025 →
borderline (but < 0.72). Mean over seeds: 0.50 vs 0.685 → 0.73 ≤ 0.75.

---

## 11. Limitations and threats to validity

1. **Identifiability:** S10 honest RTT at high util ≈ S11 fault RTT; no residual
   threshold separates them. The learned model reduces but does not remove this.
2. **Run-to-run variance:** S10 0/2 then 1/2; S11 seed 2 0.53. Two seeds are not
   enough for a robustness claim.
3. **S4/attack:** a nominal-trained model mistakes attack congestion for a link
   fault; the guard fixes it, but retraining with S4 regresses S11.
4. **Coverage:** t1 only, B6 only, seeds 1–2, duration 130 s. No t2/t3, no other
   loads, no other durations.
5. **Model dependency:** shipping `joblib` + scikit-learn; feature drift if
   telemetry changes; the model must be retrained when the topology changes.
6. **`q` is a quality score**, not backlog; no per-link one-way delay is exported.

---

## 12. Recommendations

1. **Adopt the relaxed H4 criterion** (`after ≤ 0.75·before` and
   `after < B5_after`); stop claiming strict halving.
2. **Keep analytic as the default**; keep learned + guard behind
   `feedback.predictor=learned` as experimental.
3. **Implement #1 per-link one-way delay probes** (or #2 real backlog): measure
   `δ_l + q_l` directly; this detects the step independently of `u` and is the
   only robust fix. #1/#2 cannot be tested on existing logs (no such telemetry).
4. **If learned is pursued:** per-run online calibration (baseline offset),
   training on more scenarios/topologies, ≥3 seeds, and a change-point/CUSUM
   combination; re-run S10/S11/S4.
5. **Re-check all hypotheses** on the resumed 150-run rerun (analytic default).

---

## 13. Reproduction

```bash
# train (WSL, scikit-learn 1.9.1)
python3 tools/train_learned_rtt.py --results results_rerun_full/aa381ce/t1 \
  --out models/learned_rtt.joblib --train S1 S2 --test S4 S10 S11

# run learned
python3 run.py --topo topos/t1.yaml --scenario S11 --variant B6 --seed 1 \
  --out results_small --duration 130 --tag learned --set feedback.predictor=learned

# analyze
SMALL_ROOT=results_small/t1 python3 analyze_small.py

# official checks
python3 tools/check_constants.py results_rerun_full/nogit/t1
```

Datasets: `results_rerun_full/aa381ce/t1` (training), `results_small_learned/t1`
(first live session), `results_small_guard2/t1` (guard confirmation).

---

## 14. Complete change list

No commit was made. Code changes are uncommitted in the worktree `rx-split-d160`;
docs are uncommitted in the main tree. This is the exact `git status`.

### 14.1 Code and configuration (worktree `rx-split-d160`)

| File | Status | Change | Effect |
|---|---|---|---|
| `sdn_mp/learned_rtt.py` | new | model load + `feature_vector` | one source of truth for feature order/formulas |
| `tools/train_learned_rtt.py` | new | offline training, live-identical alignment | produces the model file |
| `models/learned_rtt.joblib` | new | RandomForest(300, depth 6) on S1+S2 | learned `R_hat` |
| `sdn_mp/feedback.py` | modified | `predictor=analytic\|learned`; learned branch; `learned_z/floor/confirm` overrides; confirmed-attacker guard; `apply(..., scores=None)` | analytic default unchanged; learned optional |
| `sdn_mp/pipeline.py` | modified | passes `self.last_scores` to `feedback.apply` | guard sees the current attack state |
| `config/default.yaml` | modified | `predictor`, `learned_model`, `learned_z`, `learned_floor_ms`, `learned_confirm_windows` | flags with analytic defaults |
| `tools/check_constants.py` | modified | S11 `after ≤ 0.75·before` and `after < B5 after` (after window `t ≥ t_ev+15`) | agreed H4 criterion |

Exact config defaults:

```yaml
feedback:
  predictor: analytic
  learned_model: models/learned_rtt.joblib
  learned_z: 3.0
  learned_floor_ms: 20.0
  learned_confirm_windows: 3
```

### 14.2 Experiment and operational scripts (worktree, untracked)

| File | Purpose |
|---|---|
| `analyze_small.py` | share/detection analysis for the small matrices (`SMALL_ROOT`) |
| `run_small_learned.sh` | first 14-run matrix (B5/B6 analytic/B6 learned, S11/S10/S1/S4) |
| `run_small_guard.sh` | aborted S4-retrain run (do not use) |
| `run_small_guard2.sh` | 8-run guard confirmation |
| `train_learned.sh`, `train_learned2.sh` | WSL training (S1+S2; S1+S2+S4 rejected) |
| `stop_small.sh` | kill leftover Mininet/run.py |
| `inspect_small.sh`, `inspect2.sh`, `inspect_s4.sh`, `inspect_s10.sh` | state/feedback inspection |
| `run_fg.sh`, `launch_rerun.sh`, `progress.sh`, `pause_rerun.sh` | 150-run rerun control |
| `run_s11.sh`, `_envcheck.py` | one-off S11 run / environment check |

### 14.3 Results produced (worktree, untracked)

| Directory | Content |
|---|---|
| `results_small_learned/t1` | first live matrix (14 runs) |
| `results_small_guard2/t1` | guard confirmation (8 runs) |
| `results_small_guard/t1` | aborted S4-retrain run (do not use) |
| `results_s11_d160/` | prior 160 s B5/B6 live validation |
| `results_rerun_full/nogit/` | 150-run rerun (analytic), resumed from 31/150 |

### 14.4 Documentation (main tree)

| File | Status | Content |
|---|---|---|
| `docs/audit/01_PROBLEMS.md` | modified | P21/H4 status |
| `docs/audit/04_TEAM_FIXES.md` | new | team-fix audit |
| `docs/audit/05_P21_VALIDATION.md` | new | P21 replay matrix, refutations, live 160 s |
| `docs/audit/06_H4_PREDICTOR_ANALYSIS.md` | new | math, predictor alternatives, offline/live, guard, criterion |
| `docs/audit/07_LEARNED_PREDICTOR_REPORT.md` | new | this consolidated report |

### 14.5 Evaluation-window caveat

The two checkers differ, so do not compare their S11 numbers directly:

| checker | after window | S11 criterion |
|---|---|---|
| main tree `tools/check_constants.py` | `t ≥ t_ev + 60` (`SETTLE_S=60`) | old criterion |
| worktree `tools/check_constants.py` (used by the rerun) | `t ≥ t_ev + 15` | `after ≤ 0.75·before` and `after < B5 after` |

The 150-run rerun in `results_rerun_full/nogit` will be judged with the worktree
checker (new criterion, +15 s window).

---

## 15. Open questions for the scientific department

1. Accept `after ≤ 0.75·before` + `after < B5 after` as the H4 criterion, or
   prefer an aggregate (mean over seeds) formulation?
2. Is a learned predictor acceptable in the methodology, given the model
   dependency and the S10 non-robustness? Or should the paper stay analytic and
   present learned as future work?
3. Prioritise #1 (per-link one-way delay) or #2 (real backlog) for the robust
   fix?
4. Should S10 remain a hard specificity requirement for B6, or be reported as a
   known identifiability limit?
