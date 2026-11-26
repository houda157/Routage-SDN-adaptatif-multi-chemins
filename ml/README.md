# ML ablation (owner: M2, then M3 plugs it in)

Runs on Colab or Windows, no Mininet needed.

1. Download a subset of CIC-DDoS2019 (1-2 days of CSVs) into `ml/data/` (git-ignored).
2. Keep ONLY features the controller can compute from OpenFlow stats, with the same
   names as `config/default.yaml -> detector.features`:
   pkt_rate, byte_rate, new_flows_rate, pkt_per_flow (+ src_diversity if you add it).
3. Split by attack day / attack type, never random rows (study section 9: leakage).
4. Train LightGBM, report precision, recall, FPR, PR-AUC, Brier, inference time, model size.
5. Test on InSDN as out-of-domain.
6. Save `ml/model.pkl` (pickle of a model with predict_proba). `detector.py` loads it when
   `detector.type: lgbm` (variant B5-LGBM). Feature order = `detector.features`.
