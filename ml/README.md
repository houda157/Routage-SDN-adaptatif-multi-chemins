# ML ablation: LightGBM stage-2 detector (owner: M2)

Runs on Windows / WSL / Colab, no Mininet needed. Variant **B5-LGBM** = B5 with this model as
stage 2 (it only runs for sources whose stage-1 score passes `detector.lgbm_trigger`).

## 1. Our own labelled data (the training set)
```bash
python ml/export_dataset.py                 # results/ -> ml/data/local.csv
```
One row per source and per second, with exactly the controller's features
(`detector.features`: pkt_rate, byte_rate, new_flows_rate, pkt_per_flow, src_diversity).
Label = attacker AND attack running. It needs runs with attacks: S4, S5, S6, S7 (B5 or B4).

## 2. Train and evaluate
```bash
python ml/train.py                          # holdout = S7 (pulsing attack never seen in training)
python ml/train.py --split seed             # or: train seeds 1-2, test seed 3
```
Writes `ml/model.pkl` (git-ignored) and `ml/model_card.json`: precision, recall, FPR, PR-AUC,
Brier, ECE, inference time per row, model size, feature importance. Never split random rows:
consecutive seconds of the same run would leak (study section 9).

## 3. Out-of-domain test on real public data
Download one or two CSV days (they are large, keep them in `ml/data/`, git-ignored):
- InSDN (2020, SDN testbed): https://aseados.ucd-cs.ie/insdn-datasets-published/
- CIC-DDoS2019: https://www.unb.ca/cic/datasets/ddos-2019.html
```bash
python ml/convert_public.py ml/data/insdn/*.csv --out ml/data/insdn_features.csv
python ml/train.py --test-public ml/data/insdn_features.csv
```
`convert_public.py` turns per-flow CICFlowMeter rows into OUR per-source, per-second features.
It is an approximation (flows spread over their duration), so public data is used to TEST the
model, not to train it. Report both numbers: in-domain (S7 holdout) and out-of-domain.

## 4. Use it in a run
Copy `ml/model.pkl` to the Linux machine (same path), then
`sudo ./venv/bin/python run.py --scenario S4 --variant B5-LGBM --seed 1`.
Without `ml/model.pkl`, B5-LGBM behaves exactly like B5: check that the file is there.

## 5. Public inference API + calibration

Use one entry point so the controller, the offline tools and the tests apply the **same** feature
order and probability calibration (`ml/inference.py`):

```bash
python -c "
from ml.inference import Predictor
p = Predictor.load('ml/model.pkl', 'ml/calibration.pkl')
p.predict_score([{'pkt_rate':1000,'byte_rate':9e6,'new_flows_rate':80,'pkt_per_flow':3,'src_diversity':1}])
```

- `ml/train.py --calibration none|isotonic|platt|auto` writes `ml/calibration.pkl` next to the model.
- `none` (default): the raw LightGBM score is already well calibrated here (S7 ECE 0.009); isotonic/
  Platt *increase* the S7 ECE (~0.04), so identity is shipped.
- `auto` / `isotonic` / `platt` are available; `auto` keeps a method only if it lowers the
  grouped-CV ECE by ≥10 %, otherwise falls back to identity. See `docs/audit/03_ML_DATA.md`.

## 6. Artefacts status
- `ml/model.pkl`, `ml/model_card.json`, `ml/calibration.pkl`, `ml/data/local.csv` were
  **regenerated in this session** from the full `results_after_run/` archive (205 runs,
  166 123 rows). Old copies backed up under `%TEMP%\opencode\`.
- Report both numbers: in-domain (S7 holdout) and out-of-domain (public data converted with
  `convert_public.py`).

