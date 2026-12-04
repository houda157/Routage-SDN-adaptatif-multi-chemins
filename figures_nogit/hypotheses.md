| Id | Claim | Topo / scenario | Metric | X - Y (mean ± 95 % CI) | n | Verdict |
|---|---|---|---|---|---|---|
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S2 | goodput_mbps (B2 - B1) | 14.5 ± 3.83 | 3 | supported |
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S3 | goodput_mbps (B2 - B1) | 0.0282 ± 0.166 | 3 | inconclusive |
| H1b | ... without more ping loss | t1 S2 | ping_loss (B2 - B1) | -0.0588 ± 0.0476 | 3 | supported |
| H1b | ... without more ping loss | t1 S3 | ping_loss (B2 - B1) | 0.0156 ± 0.0198 | 3 | inconclusive |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S4 | exposure (B3 - B2) | -0.131 ± 0.0803 | 3 | supported |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S5 | exposure (B3 - B2) | 0 ± 0 | 3 | inconclusive |
| H5 | targeted mitigation protects legit goodput better than rerouting | t1 S4 | goodput_post_mbps (B5 - B3) | 0.581 ± 0.996 | 3 | inconclusive |
| H6 | control cycle p95 stays below the period Δ | t1 S1 | cycle_p95_ms (B6) | 74.89 ± 7.00 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S2 | cycle_p95_ms (B6) | 94.59 ± 18.59 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S4 | cycle_p95_ms (B6) | 70.99 ± 12.68 ms vs Δ = 1000 ms | 3 | supported |
| A1 | ablation: LP vs greedy, legit goodput | t1 S2 | goodput_mbps (B2-LP - B2) | -0.129 ± 0.565 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S4 | fp_suspect_s (B5-LGBM - B5) | -31.3 ± 108 | 3 | inconclusive |
