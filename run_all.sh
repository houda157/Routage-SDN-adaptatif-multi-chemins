#!/usr/bin/env bash
# Full campaign (owner: M4). Resumable: finished runs (DONE flag) are skipped, so it can be
# stopped (Ctrl-C) and started again at any time.
#   sudo ./run_all.sh                 # T1: 47 scenario/variant pairs x 3 seeds = 141 runs, ~6 h
#   sudo ./run_all.sh S4              # one scenario only
#   sudo TOPO=t2 ./run_all.sh         # T2 (Abilene): 4 variants x 4 scenarios x 3 seeds = 48 runs, ~2 h
#   sudo TOPO=t3 ./run_all.sh         # T3 fat-tree k=4, S12 scale: 15 runs, ~40 min
#   sudo TOPO=t3k6 SEEDS=1 ./run_all.sh   # fat-tree k=6 (45 switches), S12 only: 5 runs
#   sudo ./run_all.sh --list          # print the plan and the run count, start nothing
# Order for the weekend: T1 overnight (Sat 21:00), then T2, T3, T3k6, then tools/sweep.py.
# Each variant list is what the hypotheses need (analysis/report.py, HYPOTHESES):
#   H1 B2 vs B1 (S2,S3) - H2 B3 vs B2 (S4,S5) - H3 B4 vs B3 (S6,S7) - H4 B6 vs B5 (S10,S11)
#   H5 B5 vs B3 (S4) - H6 cycle time of B6 (S1,S2,S4,S12) - A1 B2-LP vs B2 (S2) - A2 B5-LGBM vs B5
set -u
cd "$(dirname "$0")"
PY=./venv/bin/python
SEEDS="${SEEDS:-1 2 3}"
TOPO="${TOPO:-t1}"
LIST=0
ONLY=""
for arg in "$@"; do
  if [[ "$arg" == "--list" ]]; then LIST=1; else ONLY="$arg"; fi
done
case "$TOPO" in
  t1)
    declare -A PLAN=(
      [S1]="B0 ECMP B2 B4 B6"
      [S2]="B0 ECMP B1 B2 B2-LP B4 B6"
      [S3]="B1 B2 B4 B5 B5-LGBM"
      [S4]="B2 B3 B4 B5 B5-LGBM B6"
      [S5]="B2 B3 B5 B5-LGBM"
      [S6]="B3 B4 B5 B5-LGBM"
      [S7]="B3 B4 B5"
      [S8]="B0 ECMP B2 B4 B6"
      [S9]="B0 ECMP B2 B4"
      [S10]="B5 B6"
      [S11]="B5 B6"
    ) ;;
  t2)
    declare -A PLAN=(
      [S1]="B0 ECMP B4 B5"
      [S2]="B0 ECMP B4 B5"
      [S4]="B0 ECMP B4 B5"
      [S8]="B0 ECMP B4 B5"
    ) ;;
  t3|t3k6)
    declare -A PLAN=(
      [S12]="B0 ECMP B2 B4 B6"
    ) ;;
  *) echo "unknown TOPO=$TOPO (t1, t2, t3, t3k6)"; exit 1 ;;
esac
mkdir -p results
ORDER="S1 S2 S3 S4 S5 S6 S7 S8 S9 S10 S11 S12"
n=0
for sc in $ORDER; do
  [[ -z "${PLAN[$sc]+x}" ]] && continue
  [[ -n "$ONLY" && "$sc" != "$ONLY" ]] && continue
  for v in ${PLAN[$sc]}; do
    for s in $SEEDS; do
      n=$((n + 1))
      if [[ $LIST == 1 ]]; then echo "$TOPO $sc $v seed $s"; continue; fi
      echo "=== [$n] $TOPO $sc $v seed $s  $(date +%H:%M) ==="
      $PY run.py --topo "topos/$TOPO.yaml" --scenario "$sc" --variant "$v" --seed "$s" \
        || echo "FAILED $TOPO $sc $v $s" >> results/failed.txt
    done
  done
done
[[ $LIST == 1 ]] && echo "$n runs, about $((n * 5 / 2 / 60)) h $((n * 5 / 2 % 60)) min at 2.5 min per run"
