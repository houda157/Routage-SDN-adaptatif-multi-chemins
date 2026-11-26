#!/usr/bin/env bash
# Full campaign (owner: M4). Resumable: finished runs (DONE flag) are skipped.
#   sudo ./run_all.sh            # everything below
#   sudo ./run_all.sh S2         # one scenario only
#   sudo TOPO=t2 ./run_all.sh    # the T2 (Abilene) campaign: 4 variants x 4 scenarios x 3 seeds
# Friday: only S1, S2, S4, S8 exist. Add the others to PLAN as they are written.
set -u
cd "$(dirname "$0")"
PY=./venv/bin/python
SEEDS="1 2 3"
TOPO="${TOPO:-t1}"
if [[ "$TOPO" == "t1" ]]; then
  declare -A PLAN=(
    [S1]="B0 B2 B4 B6"
    [S2]="B0 ECMP B1 B2 B2-LP"
    [S4]="B2 B3 B5 B5-LGBM"
    [S8]="B0 ECMP B2 B4"
  )
else   # generalisation check: same 4 variants everywhere
  declare -A PLAN=(
    [S1]="B0 ECMP B4 B5"
    [S2]="B0 ECMP B4 B5"
    [S4]="B0 ECMP B4 B5"
    [S8]="B0 ECMP B4 B5"
  )
fi
mkdir -p results
ONLY="${1:-}"
for sc in "${!PLAN[@]}"; do
  [[ -n "$ONLY" && "$sc" != "$ONLY" ]] && continue
  for v in ${PLAN[$sc]}; do
    for s in $SEEDS; do
      echo "=== $TOPO $sc $v seed $s ==="
      $PY run.py --topo "topos/$TOPO.yaml" --scenario "$sc" --variant "$v" --seed "$s" \
        || echo "FAILED $TOPO $sc $v $s" >> results/failed.txt
    done
  done
done
