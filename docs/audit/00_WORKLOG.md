# Worklog (chronological)

Every entry is something actually run/observed, with the decision taken. Newest at the bottom.

## 1. Initial audit
- Read `docs/tude_scientifique_routage_sdn_adaptatif_multi_chemins.md` (§1–§38) and the whole repo.
- `results_after_run/`: 218 `controller.jsonl.gz`, **0** plain `controller.jsonl`.
  `analysis/metrics.py`, `analysis/report.py`, `ml/export_dataset.py` expected the plain file.
- Consequence: `report.py --results results_after_run` crashed `KeyError: 'cycle_p95_ms'`.
- `ml/data/local.csv`: 9 982 rows / 152 positives, exactly 16 run combos (t1+t3 only),
  all present in the archive → real data but a **partial/old export**.
- `ml/model_card.json`: reproducible. Old metrics: precision 0.3866, recall 1.0, FPR 0.2,
  PR‑AUC 0.484, Brier 0.177, ECE 0.177 → weak precision/calibration.
- Regenerated `hypotheses.md` from a decompressed mirror → **byte-identical** to committed
  `figures/hypotheses.md` ⇒ committed figures are genuine.

## 2. Feedback ground truth (CORRECTION)
- Direct read of logged `state["links"][*]["fb_u"]` for t1/B6/seed1:
  **max fb_u = 0 in every scenario** (S1,S2,S4,S8,S10,S11). `cycles_with_logged_fb_u = 0`.
- Per-pair `degraded` records: S10 = 7, S11 = 8, others 0, but they never reach
  `confirm_windows` + link majority → **no `fb_u` is ever raised**.
- ⚠️ An earlier note said "S1=77, S8=196, S10=78 fb_u cycles". That was **wrong** (not from
  `fb_u`). Correct value: 0 everywhere. B6 is effectively B5 in the recorded runs.
- H4 (B6 vs B5) is therefore inconclusive for a **mechanistic** reason, not only statistics.

## 3. Code fixes applied (see §14 of the main audit)
- `sdn_mp/logger.py`: `resolve_jsonl()` + `read_jsonl()` read `.gz` transparently.
- `analysis/metrics.py`, `analysis/plots.py`: resolve `.gz`; `report.py`: `.get(metric)`.
  → `report.py --results results_after_run` works directly: **205 runs**; hypotheses identical.
- `ml/export_dataset.py`: reads `.gz`; excludes `smoke/` runs (like `metrics.all_runs`).
- `ml/convert_public.py`: `utf-8-sig` (BOM), aliases `Start Time`/`Fwd Packets`/`Fwd Bytes`/`Class`,
  `--dur-unit us|ms|s`, `isfinite` checks, warning when `--max-rows` truncates.
- Installed `pulp 3.3.2` → **40 passed, 1 skipped**; B2‑LP replay S2: 2189 moves (LP active).
- Verified: CIC with BOM now OK; InSDN-style header now OK; export from `.gz` = 217 runs /
  170 951 rows **including smoke**; with smoke excluded = 205 runs.

## 4. Dataset + model retrain
- Backup old artifacts to `%TEMP%\opencode\local_old.csv`, `model_card_old.json`, `model_old.pkl`.
- `ml/export_dataset.py --results results_after_run --out ml/data/local.csv`
  → **205 runs, 166 123 rows, 4 959 attack rows**.
- New `ml/train.py` (holdout S7): train_rows **134 457**, positives **3 793**,
  test rows **6 001 / 1 166 pos**, precision **1.0**, recall **0.9571**, FPR **0.0**,
  PR‑AUC **1.0**, Brier **0.00744**, ECE **0.00919**, model 340 KB, train 0.27 s.
- Perfect PR‑AUC flagged as suspicious → open problem P18 (verify separability, not leakage).

## 5. Calibration
- Added `ml/inference.py` (`Predictor`, `Calibrator`, `FEATURES`) and `ml/__init__.py`.
- `train.py` writes `calibration.pkl` + card fields; grouped calibration split (seed/hash),
  grouped CV selection with a "must improve 10 %" margin.
- Measured on S7 holdout: raw ECE 0.0092; isotonic 0.0436; Platt 0.0414 → **calibration hurts**.
  Decision: default `--calibration none` (identity), machinery kept; `auto/isotonic/platt` available.
  Reason: raw LightGBM is already well calibrated on this split; selection is distribution-dependent.

## 6. Feedback design (B6/S11)
- Root causes found: (a) MAD diluted by normal queueing; (b) static predicted RTT ignores
  bufferbloat; (c) `counters_explain` gate; (d) majority uses `min(min_agreeing, n)`.
- Added `feedback.excess_ms_threshold` (default 50 ms) = absolute excess of the residual over
  the pair median, under the **path‑max** counters gate.
- Enforced **absolute** `min_agreeing_agents` (no single agent can flip a link).
- Offline replay of logged states through the **new** `apply` (agent reports are inputs):
  cycles with `fb_u>0` at thr=50 → S1=0, S2=0, S4=0, S8=24, S10=49, S11=21 (max u=1.0).
  At thr=0 (old) → 0 everywhere. S10 still fires on benign queueing → open problem P16.
- Tests still pass (40 passed, 1 skipped).
- Detail + all tables: `02_FEEDBACK_S11.md`.

## 7. Overnight campaign log findings (results_after_run/overnight.log) — NEW

The log contains per-run `CHECK PASS/FAIL` verdicts plus the model_card regeneration:

| Check | Result | Meaning |
|---|---|---|
| `S11 B5 flows leave s2-s6 before=0.80 after=0.67` | FAIL | no-feedback already moves traffic off degraded link |
| `S11 B6 flows leave s2-s6 before=0.74 after=0.70` | FAIL | **feedback moves LESS than no-feedback → contradicts H4** |
| `S4 B5 attackers metered` | PASS | attackers 10.0.0.101/102 metered/dropped |
| `S4 B5 no legit flagged flagged={'10.0.0.4'}` | FAIL | **legit host flagged suspect → false positive / mitigation risk** |
| `S1 B6 few reroutes 19.8/min` | FAIL | low path adaptation |
| `S5 B5 errors=495` | — | high error count on smoke S5 |
| `S3 B5 errors=5`, `S9 B4 errors=6` | — | small but real execution errors |
| `sch_htb quantum ... big` | — | benign HTB warning, every run |

- Old `ml/model_card.json` (precision 0.3866, recall 1.0, FPR 0.2, PR-AUC 0.484, ECE 0.177) was **regenerated byte-identical** here by `20 runs → 9982 rows / 152 attack rows` — confirms committed card = this overnight snapshot.
- Original run path was `/home/adam/REPOS/TPs/rx-houda/...` (Linux), results copied to Windows. **WSL now available locally → can run live Mininet.**

## 8. New problems from overnight.log

| # | Problem | Status | Evidence | Next action |
|---|---|---|---|---|
| P21 | B6 feedback reroutes LESS off degraded link than B5 (S11) — contradicts H4 | CONFIRMED (offline) | overnight.log CHECK FAIL S11; offline gz analysis: B5 share s2-s6 0.595→0.490 (−0.106), B6 0.434→0.512 (+0.078), fb_u=0 everywhere | needs live WSL validation to confirm rule-out |
| P22 | Legit host 10.0.0.4 flagged suspect in S4 B5 — false positive | BLOCKED-offline | `state.info.scores` empty in all S4/B5 seeds (gz); cannot confirm from recorded logs | needs live WSL run or the run the overnight check used |
| P23 | S1 B6 few reroutes (19.8/min) — path adaptation weak | OPEN | overnight.log CHECK FAIL S1 | check optimizer/guard settings |
| P24 | S5 B5 errors=495 — high execution error count | OPEN | overnight.log summary S5 | read S5 B5 controller.out / errors |
| P25 | `max_decisions_per_s` unused | OPEN | grep no usage in sdn_mp/ | delete or implement |
