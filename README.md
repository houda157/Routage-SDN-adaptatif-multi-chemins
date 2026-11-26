# SDN adaptive multipath routing (Projet 11, GL3 Réseaux)

Starter code for the implementation phase. The study (phase 1) is the spec: variants B0–B6,
hypotheses H1–H6, scenarios of table 34.

## What runs where

| Part | Needs Linux + Mininet? | Who |
|---|---|---|
| `sdn_mp/` logic (telemetry, paths, cost, optimizer, guard, detector, risk, mitigation, pipeline) | **No**: tests + replay on Windows/WSL | M1, M2, M3, M5 |
| `sdn_mp/app.py` + `sdn_mp/launch.py` (controller glue) | To run it, yes | M1 (rules), M2 (stats) |
| `topos/`, `scenarios/`, `run.py`, `run_all.sh` | Yes | M4 |
| `analysis/plots.py`, `ml/` | No | M5, M2 |

## Setup

**Linux machine (M4), once:**
```bash
./install.sh
```
It installs Mininet, Open vSwitch, iperf3, hping3, a venv with OS-Ken, and runs the unit tests.

> Why OS-Ken and not Ryu: Ryu 4.34 is unmaintained and does not start on Python ≥ 3.10
> (we checked: eventlet 0.30.2 crashes on 3.10, newer eventlet breaks Ryu's imports).
> OS-Ken is the maintained fork with the same API. `sdn_mp/compat.py` uses whichever is installed.

**Windows members (no Mininet):** in WSL or plain Windows Python 3.9+
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install networkx pyyaml numpy pytest matplotlib pandas pulp
python -m pytest -q tests                            # must say "8 passed"
python tools/make_fake_log.py                        # synthetic log until M4 records a real one
python tools/replay.py results/fake/controller.jsonl --variant B5
```

## Check the testbed (M4, first thing)

```bash
# terminal 1: controller
PYTHONPATH=. ./venv/bin/python -m sdn_mp.launch --variant B0
# terminal 2: network
sudo ./venv/bin/python -m topos.build --check        # must print "0% dropped"
```
Then one full run (about 2.5 min):
```bash
sudo ./venv/bin/python run.py --scenario S2 --variant B0 --seed 1
```
On the second topology, T2 (Abilene, 11 switches, paths that share links), add `--topo`:
```bash
sudo ./venv/bin/python -m topos.build --topo topos/t2.yaml --check      # all hosts ping
sudo ./venv/bin/python run.py --topo topos/t2.yaml --scenario S2 --variant B4 --seed 1
sudo TOPO=t2 ./run_all.sh                                                  # T2 campaign, 48 runs
```
Results go to `results/t2/...`. Each T2 host sends to its own server (`dst` in `topos/t2.yaml`), and the
traffic of each scenario is written in the `traffic:` block of that file.

To see each decision live (new flow, reroute, suspect, meter/drop), open a second terminal:
```bash
python3 tools/watch.py results/t1/S2/B0/seed1/controller.jsonl          # live
python3 tools/watch.py results/t1/S2/B0/seed1/controller.jsonl --once   # after the run, with a summary
```
Results go to `results/t1/S2/B0/seed1/`. **Push that folder (or zip it) for the others: it is the first real replay log.**

## Daily workflow (who does what)

1. Windows members change **their module only**, run `python -m pytest -q tests` and
   `python tools/replay.py <log> --variant Bx`, then push.
2. At **13:00 and 20:00**, M4 pulls `main`, runs `sudo ./run_all.sh S2` (or the scenario asked for)
   and pushes/zips the `results/` folders back.
3. Everyone reads `controller.jsonl` of their runs (or plots with `analysis/plots.py --run <dir>`).
4. **Saturday 21:00 code freeze** → M4 starts `sudo ./run_all.sh` overnight (resumable).

## Repository map

```
config/default.yaml        every constant (nothing hard-coded); (S) = sensitivity analysis
config/variants/*.yaml     B0, ECMP, B1..B6, B2-LP, B5-LGBM = which features are ON
topos/t1.yaml              T1: switches, links, PORTS, hosts. Used by Mininet AND controller
topos/t2.yaml              T2 (Abilene, 11 switches) + its per-scenario traffic block
topos/build.py             builds Mininet from the YAML
sdn_mp/telemetry.py        raw counters -> STATE dict            (M2)
sdn_mp/paths.py            B0 shortest, ECMP hash, K paths       (M1)
sdn_mp/cost.py             c_e and phi1/phi2/phi3                (M5)
sdn_mp/optimizer.py        greedy (done), LP min-max (TODO)      (M5)
sdn_mp/guard.py            hysteresis, hold time, switch cost    (M5)
sdn_mp/detector.py         EWMA + CUSUM + gating, LightGBM hook  (M3)
sdn_mp/risk.py             link exposure r_e, control risk       (M3)
sdn_mp/mitigation.py       meter -> drop -> release              (M3)
sdn_mp/feedback.py         B6, TODO                              (M2)
sdn_mp/pipeline.py         one control cycle, calls all of the above
sdn_mp/app.py              OpenFlow glue: rules, stats, meters, logging
sdn_mp/launch.py           starts the controller (replaces ryu-manager)
scenarios/library.py       S1, S2, S4, S8 done; others TODO      (M4)
run.py / run_all.sh        one run / full campaign               (M4)
tools/replay.py            test the logic on a recorded log, no Mininet
tools/watch.py             print the controller's decisions in plain words (live or after)
tools/make_fake_log.py     synthetic log for day-1 testing
analysis/plots.py          summary.csv + figures                 (M5)
ml/README.md               LightGBM ablation steps               (M2)
tests/test_pipeline.py     unit tests, add yours
```

## The frozen interface: STATE

Every cycle (Δ = 1 s) the controller builds one dict and gives it to `pipeline.step()`:
```
state["links"]["s1-s2"]  = {u, v, cap_mbps, delay_ms, up, bps, util, loss, q, age}
state["flows"][key]      = {src, dst, proto, sport, dport, path:[sw...], bps, pps, age, last_move}
state["sources"][ip]     = {byte_rate, pkt_rate, n_flows, new_flows_rate, pkt_per_flow}
state["control"]         = {packet_in_rate, flow_mod_rate}
```
`pipeline.step(state)` returns `{"changes": {flow: new_path}, "mitigation": {ip: meter|drop|release}, "info", "timings"}`.
**Do not rename these keys without telling everyone.** Add new keys freely.

## Known limits of the starter code (to fix or report)

- Links are directed; T1 has fixed port numbers so the controller does not need LLDP.
- The controller drops ARP: Mininet must use static ARP (`run.py` and `topos.build` do it).
- Flow demand = measured rate, so a flow squeezed on a congested link looks smaller than it wants
  to be (study section 11, latent demand).
- ECMP is done per flow by hashing in the controller, not with an OVS select group.
- Replay is open loop: good to check reactions and timing, not to measure goodput.
- Not tested on a real Mininet yet: the OpenFlow messages were checked against OS-Ken's encoder
  with fake switches (all FlowMod / PacketOut / MeterMod serialize), the logic has unit tests.
