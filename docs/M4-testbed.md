# M4: testbed, scenarios, campaign

Branch `m4-testbed`. Everything here runs on the Linux machine.

## What is in the branch
| File | What it does |
|---|---|
| `scenarios/library.py` | **S3** flash crowd (legit surge of new short flows, no attack: FPR), **S9** saturated network (S2 traffic x 2, more than all paths can carry: safe behaviour), **S12** scale (fat-tree traffic). Every scenario works on T1, T2 and T3. |
| `topos/make_fattree.py` | Generates a k-ary fat-tree: `topos/t3.yaml` (k=4, 20 switches, 16 hosts) and `topos/t3k6.yaml` (k=6, 45 switches, 54 hosts), with servers, attackers and a `traffic` block. |
| `run_all.sh` | The full plan, one variant list per scenario chosen for the hypotheses (header of the file). `--list` prints the runs and the time. T1 = 141 runs (~6 h), T2 = 48 (~2 h), T3 = 15 (~40 min). |
| `tools/smoke.sh` | Integration test after the merge: one short run per scenario, then a one-line summary each in `results/smoke/summary.txt`. |
| `tests/test_m4_testbed.py` | Topology checks (ports, interface name length, reachability) and every scenario on every topology. |

## Saturday
```bash
git checkout main && git pull                       # after the merge at 14:00
sudo ./tools/smoke.sh                               # ~15-20 min, send results/smoke/summary.txt
sudo ./venv/bin/python -m topos.build --topo topos/t3.yaml --check    # fat-tree pings
```
21:00 code freeze, then:
```bash
sudo ./run_all.sh                                   # T1 overnight, ~6 h, resumable
```
Sunday morning: `sudo TOPO=t2 ./run_all.sh`, `sudo TOPO=t3 ./run_all.sh`,
`sudo TOPO=t3k6 SEEDS=1 ./run_all.sh`, then `sudo ./venv/bin/python tools/sweep.py` (M5).
Zip `results/` and share it after each block. Failed runs are listed in `results/failed.txt`.
