# `nogit/` raw data excluded from the branch

`results_rerun_full/nogit/` is the incomplete new-model, seeds 1-3 rerun
(118 runs). It is intentionally not committed:

- total size ~1.2 GB;
- `t1/S5/B5-LGBM/seed2/controller.out` is ~688 MB and
  `controller.jsonl` is ~259 MB, above GitHub's 100 MB per-file limit;
- the campaign is incomplete and in-sample (seeds 1-3 were used for training).

The usable summary is in `docs/audit/09_FINAL_COMPARISON.md` and
`docs/audit/10_ALL_RESULTS_AND_FEEDBACK_AB.md`. The complete old-model
`aa381ce/` set and the historical `results_after_run/` set remain tracked.
