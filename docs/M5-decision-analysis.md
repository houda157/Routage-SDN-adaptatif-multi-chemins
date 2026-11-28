# M5: decision (LP) and analysis

Branch `m5-decision-analysis`. Nothing here needs Mininet.

## What is in the branch
| File | What it does |
|---|---|
| `sdn_mp/optimizer.py` | `lp()`: fractional path LP (PuLP + CBC), min-max utilisation under ρ·C_e, then rounding to one path per flow. Runs every `lp_every_n_cycles`, falls back to greedy if the solver fails. Variant **B2-LP**. |
| `analysis/metrics.py` | All per-run metrics of study section 35 (QoS, stability, security, control cost). Definitions are in the file header: copy them into the report's method section. |
| `analysis/report.py` | `results/` -> `figures/runs.csv`, `table.csv` (mean ± 95 % CI), `hypotheses.md` (H1-H6 + ablations, paired by seed) and figures 1, 3-8. |
| `analysis/plots.py` | Fig 2 (time series of one run), now works on T1, T2 and T3. |
| `tools/sweep.py` | Sensitivity analysis (section 36): one parameter at a time, online on Mininet or offline on a recorded log (detector knobs). |
| `tools/make_fake_run.py` | Fake finished runs to build the report pipeline before real results exist. Never report these numbers. |
| `run.py` | `--set key=value` and `--tag` for the sweep. |

## Try it without Linux
```bash
python tools/make_fake_run.py                              # results_fake/
python analysis/report.py --results results_fake --out figures_fake
python -m pytest -q tests/test_m5_decision.py
```

## Once real results arrive
```bash
python analysis/report.py                                  # figures/ + hypotheses.md
python analysis/plots.py --run results/t1/S4/B5/seed1      # fig 2 for the report
python tools/sweep.py --offline results/t1/S4/B5/seed1     # detector sensitivity, no Mininet
```
On Linux, after the main campaign: `sudo ./venv/bin/python tools/sweep.py` (33 runs, about 1.4 h).

## Figures
1 goodput per variant · 2 time series of one run · 3 RTT p95 · 4 reroutes vs goodput (stability)
· 5 false positives vs detection delay · 6 goodput vs exposure (risk trade-off) · 7 cycle time vs
graph size (H6) · 8 sensitivity curves.
