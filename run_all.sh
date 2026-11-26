#!/usr/bin/env bash
# Full campaign (owner: M4). Resumable: finished runs (DONE flag) are skipped.
#   sudo ./run_all.sh            # everything below
#   sudo ./run_all.sh S2         # one scenario only
# Friday: only S1, S2, S4, S8 exist. Add the others to PLAN as they are written.
set -u
cd "$(dirname "$0")"
PY=./venv/bin/python
SEEDS="1 2 3"
declare -A PLAN=(
  [S1]="B0 B2 B4 B6"
  [S2]="B0 ECMP B1 B2 B2-LP"
  [S4]="B2 B3 B5 B5-LGBM"
  [S8]="B0 ECMP B2 B4"
)
mkdir -p results
ONLY="${1:-}"
for sc in "${!PLAN[@]}"; do
  [[ -n "$ONLY" && "$sc" != "$ONLY" ]] && continue
  for v in ${PLAN[$sc]}; do
    for s in $SEEDS; do
      echo "=== $sc $v seed $s ==="
      $PY run.py --scenario "$sc" --variant "$v" --seed "$s" || echo "FAILED $sc $v $s" >> results/failed.txt
    done
  done
done
