| Id | Claim | Topo / scenario | Metric | X - Y (mean ± 95 % CI) | n | Verdict |
|---|---|---|---|---|---|---|
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S2 | goodput_mbps (B2 - B1) | 10.7 ± 14.1 | 3 | inconclusive |
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S3 | goodput_mbps (B2 - B1) | 0.0918 ± 0.0845 | 3 | supported |
| H1b | ... without more ping loss | t1 S2 | ping_loss (B2 - B1) | 0.00401 ± 0.0279 | 3 | inconclusive |
| H1b | ... without more ping loss | t1 S3 | ping_loss (B2 - B1) | 0.0134 ± 0.00765 | 3 | contradicted |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S4 | exposure (B3 - B2) | 0.243 ± 0.101 | 3 | contradicted |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S5 | exposure (B3 - B2) | 0 ± 0 | 3 | inconclusive |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S6 | reroutes_per_min (B4 - B3) | -287 ± 375 | 3 | inconclusive |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S7 | reroutes_per_min (B4 - B3) | -524 ± 392 | 3 | supported |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S6 | goodput_post_mbps (B4 - B3) | -0.00753 ± 0.102 | 3 | inconclusive |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S7 | goodput_post_mbps (B4 - B3) | 0.0663 ± 0.209 | 3 | inconclusive |
| H4 | B6 lowers RTT p95 under a QoS fault invisible to counters | t1 S11 | rtt_p95_ms (B6 - B5) | -64.5 ± 34.2 | 3 | supported |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S10 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S11 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H5 | targeted mitigation protects legit goodput better than rerouting | t1 S4 | goodput_post_mbps (B5 - B3) | 4.78 ± 6 | 3 | inconclusive |
| H6 | control cycle p95 stays below the period Δ | t1 S1 | cycle_p95_ms (B6) | 9.09 ± 1.21 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S2 | cycle_p95_ms (B6) | 54.06 ± 42.55 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S4 | cycle_p95_ms (B6) | 20.01 ± 7.16 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t3 S12 | cycle_p95_ms (B6) | 934.70 ± 194.05 ms vs Δ = 1000 ms | 3 | check |
| A1 | ablation: LP vs greedy, legit goodput | t1 S2 | goodput_mbps (B2-LP - B2) | 0.0287 ± 0.415 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S4 | fp_suspect_s (B5-LGBM - B5) | -12.7 ± 33.7 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S6 | fp_suspect_s (B5-LGBM - B5) | -22 ± 0 | 3 | supported |
