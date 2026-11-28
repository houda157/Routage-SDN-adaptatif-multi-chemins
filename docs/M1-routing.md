# M1: routing and OpenFlow rules

Branch `m1-routing`.

## What is in the branch
| File | What it does |
|---|---|
| `sdn_mp/demand.py` | Flow demand estimate (study section 11, latent demand). A TCP flow squeezed on a congested link (≥ 90 %) or whose counters just restarted after a new rule/reroute (< 3 s) keeps its recent peak rate instead of the measured one, so the optimizer does not pile flows on a full link or think a just-moved flow needs nothing. The measured value stays in `bps_measured`. |
| `sdn_mp/app.py` | **Install confirmation**: a Barrier to every switch touched by an install; when all replies are back the controller logs `install` with its latency in ms (control metric of section 35: time to install). Unconfirmed after 5 s -> `error`. Each `cycle` record now has `n_rules` (flow-table size, H6 and S5), `install_ms` and `pending_barriers`. |
| `config/default.yaml` | `openflow.verify_install`, `demand.*`. |
| `tests/test_m1_routing.py` | Demand estimate, and the real OpenFlow messages serialised by OS-Ken against fake switches (skipped where OS-Ken is not installed). |

## Run on Linux
```bash
sudo ./venv/bin/python run.py --scenario S2 --variant B2 --seed 1
grep '"type": "install"' results/t1/S2/B2/seed1/controller.jsonl | head     # install latency per reroute
```

## What to check
- `install` lines appear for every `flow_new` and `reroute`; latency a few ms on Mininet.
- No `install not confirmed` errors.
- S2: fewer flows piled on path A by B1/B2 than before (compare `reroutes` and goodput with main).
