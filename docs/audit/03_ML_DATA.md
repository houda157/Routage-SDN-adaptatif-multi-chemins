# ML data, model, calibration — details

## 1. Dataset provenance
- `results_after_run/`: 217 runs with `DONE` (incl. `smoke/`), logs are `.gz`.
- Old `ml/data/local.csv`: **9 982 rows / 152 positives**, 16 run combos (t1 + t3).
  Real export (all combos exist in the archive) but a partial/old snapshot.
- New export (`export_dataset.py`, smoke excluded): **205 runs, 166 123 rows, 4 959 attack rows**,
  covering t1/t2/t3, all campaign seeds.
- `export_dataset.py` now reads `.gz` and skips `smoke/` (smoke reuses campaign keys).

## 2. Model: old vs new (holdout S7)
| Metric | Old (16 runs) | New (205 runs) |
|---|---|---|
| train_rows | 7 547 | 134 457 |
| train_positives | 106 | 3 793 |
| test rows / positives | 411 / 46 | 6 001 / 1 166 |
| precision | 0.3866 | **1.0** |
| recall | 1.0 | 0.9571 |
| FPR | 0.2 | 0.0 |
| PR-AUC | 0.484 | **1.0** |
| Brier | 0.177 | 0.00744 |
| ECE | 0.177 | 0.00919 |
| model size | ~199 KB | 340 KB |
| train time | — | 0.27 s |
| inference | ~1.85 µs/row | ~0.9–1.2 µs/row |

⚠️ Perfect PR-AUC / FPR 0 is **suspicious**: likely trivial separation of synthetic attack vs
legit features, not leakage (split is by scenario S7, no row split). **P18**: quantify
per-feature separation (e.g. pkt_rate attacker vs legit) before claiming quality.

## 3. Calibration
- `ml/inference.py`: `Predictor`, `Calibrator` (isotonic / Platt / none), `FEATURES`.
- `ml/train.py`: grouped calibration split (one seed, else stable hash), grouped-CV method
  selection with a "must lower ECE by ≥10 %" margin, saves `calibration.pkl` next to the model.
- Measured on the S7 holdout:

| Method | ECE | Brier |
|---|---|---|
| none (raw) | **0.00919** | **0.00744** |
| isotonic | 0.04360 | 0.01689 |
| Platt | 0.04145 | 0.01599 |

⇒ Calibration **hurts the S7 holdout** because the raw score is already well calibrated there;
the calibration set (non-S7) prefers isotonic, which does not transfer to S7.
Decision: ship `--calibration none` (identity `calibration.pkl`) + keep the machinery.

## 4. `convert_public.py`
- Reads `encoding="utf-8-sig"` (BOM), normalises `\ufeff`.
- Aliases include CIC and InSDN-style names (`Start Time`, `Fwd Packets`, `Fwd Bytes`, `Class`).
- `--dur-unit us|ms|s` (default `us` = CICFlowMeter); `isfinite` on ts/dur/pkts/bytes.
- `--max-rows` prints a warning when truncating.
- Still approximate (§9): per-flow CIC values spread uniformly over the window; use for testing,
  not training.

## 5. Reproduce
```powershell
python ml/export_dataset.py --results results_after_run --out ml/data/local.csv
python ml/train.py --data ml/data/local.csv --out ml/model.pkl          # calibration none by default
python ml/train.py --data ml/data/local.csv --out ml/model.pkl --calibration auto   # optional
python -c "from ml.inference import Predictor; p=Predictor.load('ml/model.pkl','ml/calibration.pkl'); print(p.predict_score([{'pkt_rate':1000,'byte_rate':9e6,'new_flows_rate':80,'pkt_per_flow':3,'src_diversity':1}]))"
```

## 6. Assumptions / notes
- New metrics are **not comparable** to the old card: different training size, test set (6001 vs
  411 rows) and topology coverage (t2 added).
- Old artifacts backed up to `%TEMP%\opencode\{local_old.csv,model_card_old.json,model_old.pkl}`.
- Detector still uses the raw score (P19); calibration is available via `ml/inference.py` but
  enabling it in the controller requires re-tuning the thresholds.
