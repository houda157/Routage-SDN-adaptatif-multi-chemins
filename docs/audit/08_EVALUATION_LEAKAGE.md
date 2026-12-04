# 08 — Evaluation leakage in the rerun, and the clean held-out protocol

## 1. Finding

`ml/model.pkl` (commit `497abd5`) was trained on `results_after_run` with
`ml/train.py --split runs`: **178 train runs / 26 test runs**, scenario-stratified,
grouped by run ID (`ml/train.py:97-118`). The 26 test run IDs are recorded in
`ml/model_card.json:test_run_ids`.

The rerun (`tools/rerun_full.sh`) repeats **the same run IDs** as the source
campaign. Therefore:

- 131 of the 150 rerun runs are in the model's **training** set;
- only 19 are held out (17 completed when this was written);
- detection numbers computed on in-sample runs are optimistic.

In particular, the `hping3` verification run `t1|S4|B5|1` is **in-sample**
(not listed in `test_run_ids`): its 3.18 s detect / 13 s FP is a smoke test, not a
validation of detector generalization.

The old `aa381ce` model used `--split scenario` (holdout S7), so its S4 numbers
are in-sample too.

## 2. Clean evaluation rule

1. Report `detect_delay_s`, `mitigate_delay_s`, `fp_suspect_s`, `fp_mitigations`
   **only on run IDs in `ml/model_card.json:test_run_ids`**.
2. Report system metrics (goodput, reroutes, cycle time) on all runs: they validate
   code and behaviour, not detector accuracy.
3. Never present in-sample detection as generalization.

## 3. Clean held-out S4 (4 runs)

| run | detect new | detect aa | mitig new | mitig aa | fp_sus new | fp_sus aa |
|---|---|---|---|---|---|---|
| S4 B3 s2 | 2.84 | 3.14 | nan | nan | 158 | 74 |
| S4 B4 s1 | 2.55 | 3.70 | nan | nan | 15 | 0 |
| S4 B5-LGBM s2 | 1.59 | 3.89 | 4.72 | 6.94 | 0 | 0 |
| S4 B6 s1 | 1.75 | 3.65 | 4.88 | 6.72 | 0 | 0 |
| **mean** | **2.18** | **3.59** | **4.80** | **6.83** | **43.25** | **18.50** |

Interpretation:

- The new model detects ~1.4 s faster and mitigates ~2 s faster on held-out runs.
- B5-LGBM and B6 remain at **0** false suspects in both models.
- B3 (no memory) and B4 (hysteresis) have more false suspects with the new model.
  The variant ordering still holds (B3 > B4 > B5/B6), but the absolute FP is higher.
- The mean FP is dominated by B3; report per variant.

## 4. Other held-out results available now

- `t1|S3|B5|2` (flash crowd, no attack): new **207** s FP vs aa **199** s. This is a
  pre-existing scenario/variant false positive, not a new-model regression (P22).
- S5/S7/S10/S11 held-out runs on the seeds 1-3 rerun are pending; that rerun was
  stopped in favour of the clean seeds 4-6 campaign (§7).
  `python3 tools/heldout_eval.py results_rerun_full/nogit` still works on it.

## 5. Why the model is not retrained now

Changing `ml/model.pkl` while the rerun is running would make the campaign
inconsistent (early runs use the old model, later runs the new one). The current
rerun is a code/behaviour validation with a fixed model; the clean detector
evaluation uses the model's existing held-out runs.

A fully clean retrain is a separate step:

- grouped split by run ID, holding out **≥ 20 % of each attack scenario**
  (especially S4/S5/S7), or train on t1 and test on t2+t3;
- retrain, then run a **fresh** campaign with the clean model;
- never train on the run IDs that the evaluation campaign will use.

## 6. Reproduction

```
python3 tools/heldout_eval.py results_rerun_full/nogit
python3 tools/heldout_eval.py results_rerun_full/aa381ce
```

## 7. Clean campaign (seeds 4-6)

The seeds 1-3 rerun was stopped because 131/150 of its runs are in-sample. The
clean full campaign is the same 204-run plan on **seeds 4, 5, 6**
(`tools/run_clean_all.sh`), written to `results_clean/`. The deployed model was
trained on seeds 1-3 only, so every seed 4-6 run is genuinely held out; no
retraining is needed. The campaign runs `tools/check_constants.py` and
`analysis/report.py --out figures_clean` at the end.

```
grep -a '^=== ' results_clean/run_clean.log | tail
```

### 7.1 First attempt invalid: stale controllers on port 6653

The first clean attempt (21:27, 124/204) wrote ~866-byte iperf JSON files with
`"connected": []`, `"intervals": []` and 0 bytes, while ping to `10.0.0.200`
still reported 0% loss. Diagnosis:

- `run.py` starts its controller as a child process
  (`python -m sdn_mp.launch ... --port 6653`).
- Killing a run or a campaign (`pkill run.py`, `test_b0.sh`, `stop_current.sh`)
  leaves that controller orphaned and bound to 6653.
- Every later run's controller dies with
  `OSError: [Errno 98] Address already in use`; OVS then attaches to the
  **stale** controller from an earlier run. ICMP is forwarded, but the stale
  controller's config/datapath does not carry the new TCP iperf flows, so the
  client produces an empty JSON.
- Separately, a killed run left `a1-eth0`/`s1-eth14` in the root namespace, so
  `build_net` failed with `RTNETLINK answers: File exists`; `mn -c` alone did
  not remove those links.

Fix applied:

- `tools/run_clean.sh` now runs `pkill -f '[s]dn_mp.launch'` **before and after
  every run**, in addition to the `iperf3`/`hping3` cleanup and `mn -c`.
- The operator cleanup (`stop_current.sh`, deep clean) now kills orphaned
  controllers and deletes leftover Mininet links and OVS bridges.
- Verification: a single `t1 S1 B0 seed4` produced a **66,693-byte** iperf
  JSON (`sum_received` non-zero). The clean campaign was restarted at 09:39 on
  seeds 4-6; run 1 (`S1 B0 seed4`) is valid. The 203 invalid runs were deleted,
  so `results_clean/` now contains only valid data.

## 7.2 Final status (clean campaign)

The clean campaign finished with **204/204 valid runs** (seeds 4-6, new
`runs`-split model). The final report counts 204 runs and no `iperf_*.json`
below 2 KB. Three bad runs were rerun and validated: `t1 S11 B5 seed5`,
`t2 S2 B0 seed6`, and `t1 S6 B5-LGBM seed6`.

- Clean results: `results_clean/` (204 meta/DONE, `checks.txt`,
  `run_clean.log`).
- Clean figures: `figures_clean/` (204 runs, `table.csv`,
  `hypotheses.md`).
- Old-model comparison: `figures_aa/` (204 runs).
- New-model in-sample comparison: `figures_nogit/` (118 runs only; the
  `nogit` archive is incomplete for S6/S7/S10/S11 and part of held-out S4).
- Final write-up: `docs/audit/09_FINAL_COMPARISON.md`.
- Scientific doc: `docs/tude_scientifique_routage_sdn_adaptatif_multi_chemins.md`
  now has a post-hoc validation section (`XV`) and version 1.1.

The clean 204-run numbers supersede the earlier 150-run and 217-run tables.
The old `aa381ce` results remain useful as a baseline, not as the primary
evidence. Main limitations: only three seeds (wide confidence intervals),
incomplete `nogit` archive, S11 B6 flow check failing on 2/3 seeds, S1 B6
seed5 at 10.8 reroutes/min, weak S5 low-rate detection, and S12 p95 above
1 s.
