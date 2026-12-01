| Id | Claim | Topo / scenario | Metric | X - Y (mean ± 95 % CI) | n | Verdict |
|---|---|---|---|---|---|---|
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S2 | goodput_mbps (B2 - B1) | 12.1 ± 8.26 | 3 | supported |
| H1 | B2 raises legit goodput vs B1 under unbalanced load | t1 S3 | goodput_mbps (B2 - B1) | 0.166 ± 0.284 | 3 | inconclusive |
| H1b | ... without more ping loss | t1 S2 | ping_loss (B2 - B1) | 0.00803 ± 0.00498 | 3 | contradicted |
| H1b | ... without more ping loss | t1 S3 | ping_loss (B2 - B1) | 0.0108 ± 0.0104 | 3 | contradicted |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S4 | exposure (B3 - B2) | 0.0968 ± 0.538 | 3 | inconclusive |
| H2 | B3 lowers legit exposure to suspect links vs B2 | t1 S5 | exposure (B3 - B2) | 0 ± 0 | 3 | inconclusive |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S6 | reroutes_per_min (B4 - B3) | -475 ± 565 | 3 | inconclusive |
| H3 | B4 makes fewer useless reroutes than B3 after a false/short alert | t1 S7 | reroutes_per_min (B4 - B3) | -526 ± 450 | 3 | supported |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S6 | goodput_post_mbps (B4 - B3) | 0.0318 ± 0.0704 | 3 | inconclusive |
| H3b | ... and recovers at least as well (goodput after the event) | t1 S7 | goodput_post_mbps (B4 - B3) | 0.456 ± 2.92 | 3 | inconclusive |
| H4 | B6 lowers RTT p95 under a QoS fault invisible to counters | t1 S11 | rtt_p95_ms (B6 - B5) | -1 ± 83.8 | 3 | inconclusive |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S10 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H4b | ... and never mitigates a legit host because of bad feedback | t1 S11 | fp_mitigations (B6 - B5) | 0 ± 0 | 3 | supported |
| H5 | targeted mitigation protects legit goodput better than rerouting | t1 S4 | goodput_post_mbps (B5 - B3) | 4.06 ± 1.96 | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S1 | cycle_p95_ms (B6) | 8.01 ± 2.58 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S2 | cycle_p95_ms (B6) | 57.59 ± 8.02 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t1 S4 | cycle_p95_ms (B6) | 21.25 ± 10.54 ms vs Δ = 1000 ms | 3 | supported |
| H6 | control cycle p95 stays below the period Δ | t3 S12 | cycle_p95_ms (B6) | 933.61 ± 85.54 ms vs Δ = 1000 ms | 3 | check |
| A1 | ablation: LP vs greedy, legit goodput | t1 S2 | goodput_mbps (B2-LP - B2) | -0.286 ± 0.453 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S4 | fp_suspect_s (B5-LGBM - B5) | -12.7 ± 32.3 | 3 | inconclusive |
| A2 | ablation: LightGBM vs EWMA detector, false positives | t1 S6 | fp_suspect_s (B5-LGBM - B5) | -47 ± 0 | 3 | supported |
