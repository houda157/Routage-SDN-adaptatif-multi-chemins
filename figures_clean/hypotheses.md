| Id | Claim | Topo / scenario | Metric | X - Y (mean ± 95 % CI) | n | Verdict |
|---|---|---|---|---|---|---|
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S2 | goodput_mbps (B2 - B1) | 11.9 ± 11.7 | 3 | supported |
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S3 | goodput_mbps (B2 - B1) | 0.0953 ± 0.198 | 3 | inconclusive |
| H1b | ... without more ping loss | t1 S2 | ping_loss (B2 - B1) | -0.0337 ± 0.019 | 3 | supported |
| H1b | ... without more ping loss | t1 S3 | ping_loss (B2 - B1) | 0.0101 ± 0.00872 | 3 | contradicted |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S4 | exposure (B3 - B2) | -0.0579 ± 0.111 | 3 | inconclusive |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S5 | exposure (B3 - B2) | 0 ± 0 | 3 | inconclusive |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S6 | reroutes_per_min (B4 - B3) | -523 ± 233 | 3 | supported |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S7 | reroutes_per_min (B4 - B3) | -622 ± 212 | 3 | supported |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S6 | goodput_post_mbps (B4 - B3) | 0.0152 ± 0.0999 | 3 | inconclusive |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S7 | goodput_post_mbps (B4 - B3) | -0.111 ± 0.265 | 3 | inconclusive |
| H4 | B6 lowers RTT p95 under a QoS fault invisible to counters | t1 S11 | rtt_p95_ms (B6 - B5) | 24.7 ± 131 | 3 | inconclusive |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S10 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S11 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H5 | targeted mitigation protects legit goodput better than rerouting | t1 S4 | goodput_post_mbps (B5 - B3) | 0.512 ± 2.17 | 3 | inconclusive |
| H6 | control cycle p95 stays below the period Δ | t1 S1 | cycle_p95_ms (B6) | 70.43 ± 108.66 ms vs Δ = 1000 ms | 2 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S2 | cycle_p95_ms (B6) | 105.02 ± 19.09 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S4 | cycle_p95_ms (B6) | 71.88 ± 28.78 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t3 S12 | cycle_p95_ms (B6) | 1066.62 ± 226.88 ms vs Δ = 1000 ms | 3 | check |
| A1 | ablation: LP vs greedy, legit goodput | t1 S2 | goodput_mbps (B2-LP - B2) | -0.843 ± 1.68 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S4 | fp_suspect_s (B5-LGBM - B5) | 0 ± 0 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S6 | fp_suspect_s (B5-LGBM - B5) | -50.7 ± 20.7 | 3 | supported |
