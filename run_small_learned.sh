#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
OUT=results_small_learned
mkdir -p "$OUT"
LOG="$OUT/small.log"
: > "$LOG"
exec > >(tee -a "$LOG") 2>&1
DUR=130
i=0
total=14
run() {
  i=$((i + 1))
  local sc=$1 var=$2 seed=$3 tag=$4; shift 4
  echo "=== [$i/$total] $sc $var seed $seed tag $tag $(date +%H:%M) ==="
  python3 run.py --topo topos/t1.yaml --scenario "$sc" --variant "$var" --seed "$seed" \
    --out "$OUT" --duration "$DUR" --tag "$tag" "$@" \
    || echo "FAILED $sc $var $seed $tag" >> "$OUT/failed.txt"
}
run S11 B6 1 learned --set feedback.predictor=learned
run S11 B6 2 learned --set feedback.predictor=learned
run S11 B6 1 analytic130
run S11 B6 2 analytic130
run S11 B5 1 control130
run S11 B5 2 control130
run S10 B6 1 learned --set feedback.predictor=learned
run S10 B6 2 learned --set feedback.predictor=learned
run S10 B6 1 analytic130
run S10 B6 2 analytic130
run S1 B6 1 learned --set feedback.predictor=learned
run S1 B6 2 learned --set feedback.predictor=learned
run S4 B6 1 learned --set feedback.predictor=learned
run S4 B6 2 learned --set feedback.predictor=learned
echo "##### done $(date)"
cat "$OUT/failed.txt" 2>/dev/null || true
