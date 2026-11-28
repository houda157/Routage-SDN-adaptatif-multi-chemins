# M3: security (detector, risk, mitigation, attack scenarios)

Branch `m3-security`. Logic tested without Mininet; the scenarios need the Linux machine.

## What is in the branch
| File | What it does |
|---|---|
| `scenarios/security.py` | **S5** low-rate attack (a new flow per packet, ~300 Packet-In/s, almost no bandwidth), **S6** injected false positive (no attacker; one legit host sends a 6 s attack-like burst), **S7** short alerts (pulsing flood, 4 s on / 12 s off, 5 pulses). Work on T1 and T2. |
| `sdn_mp/pipeline.py` | From B3: flows of a **suspect** source are pinned on their path. Rerouting an attack only spreads it onto healthy paths (study section 25); the legit flows move away and B5 handles the source. Switch: `security.pin_suspect_flows`. |
| `sdn_mp/detector.py` | `detector.min_abs_spread`: absolute floor of the "normal" spread per feature. Without it, a feature that is always 0 during warm-up (new flows/s) turned ONE new legit flow into z = 10^6, a false positive. |
| `tests/test_m3_security.py` | Scenarios on T1/T2, new-flow storm flagged but not one new legit flow, pinning from B3 and not in B2. |

## Run on Linux
```bash
sudo ./venv/bin/python run.py --scenario S5 --variant B5 --seed 1
sudo ./venv/bin/python run.py --scenario S6 --variant B4 --seed 1
sudo ./venv/bin/python run.py --scenario S7 --variant B3 --seed 1
python3 tools/watch.py results/t1/S5/B5/seed1/controller.jsonl --once
```

## What to check in the results
- S5: SUSPECT on .101/.102 driven by new flows/s, with low bandwidth. Packet-In/s drops after METER/DROP.
- S6: every SUSPECT is a false positive. Compare reroutes of B3 and B4 (H3). B5 must RELEASE the host.
- S7: B3 reroutes at every pulse, B4 much less; recovery time after the last pulse.
