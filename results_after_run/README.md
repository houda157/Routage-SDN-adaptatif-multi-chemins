# Campaign results, run of 28-29/11/2026

Copy of `results/` produced by `sudo ./tools/overnight.sh` (smoke, step-3 checks, LightGBM,
T1 + T2 + T3 campaign: 205 runs, 0 failed). Every `controller.jsonl` is gzipped
(`controller.jsonl.gz`) to keep the repo small; nothing else changed.

- `overnight.log`: full log of the run, incl. the `CHECK PASS/FAIL` lines (step 3)
- `smoke/summary.txt`: smoke test summary
- `pre_freeze/`: runs made before the 28/11 fixes, not part of the campaign
- report outputs: `figures/` at the repo root (`hypotheses.md`, `table.csv`, `runs.csv`, figures)

Re-run the analysis from this copy:
```bash
find results_after_run -name 'controller.jsonl.gz' -exec gunzip -k {} \;
python analysis/report.py --results results_after_run --out figures
```
