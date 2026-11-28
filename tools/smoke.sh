#!/usr/bin/env bash
# Integration smoke test (owner: M4), Saturday 14:00-18:00 after merging every branch into main.
# One SHORT run (45 s of measurement, about 1.2 min) per scenario with one variant that uses the
# new code, then a one-line summary per run. Send results/smoke/summary.txt to the team.
#   sudo ./tools/smoke.sh            # T1, all 12 scenarios (S12 on T3), ~15-20 min
#   sudo ./tools/smoke.sh S5 S6      # only these
set -u
cd "$(dirname "$0")/.."
PY=./venv/bin/python
declare -A PICK=( [S1]=B6 [S2]=B2-LP [S3]=B5 [S4]=B5 [S5]=B5 [S6]=B4 [S7]=B4 [S8]=B4
                  [S9]=B4 [S10]=B6 [S11]=B6 [S12]=B6 )
LIST="${*:-S1 S2 S3 S4 S5 S6 S7 S8 S9 S10 S11 S12}"
OUT=results/smoke
mkdir -p "$OUT"
: > "$OUT/summary.txt"
for sc in $LIST; do
  v=${PICK[$sc]}
  topo=t1; [[ $sc == S12 ]] && topo=t3
  echo "=== smoke $topo $sc $v ==="
  if $PY run.py --topo "topos/$topo.yaml" --scenario "$sc" --variant "$v" --seed 1 --duration 45 \
       --out "$OUT" --force; then
    line=$($PY tools/watch.py "$OUT/$topo/$sc/$v/seed1/controller.jsonl" --once | tail -1)
    echo "OK   $topo $sc $v  $line" | tee -a "$OUT/summary.txt"
  else
    echo "FAIL $topo $sc $v  (see $OUT/$topo/$sc/$v/seed1/controller.out)" | tee -a "$OUT/summary.txt"
  fi
done
echo; cat "$OUT/summary.txt"
