#!/usr/bin/env bash
# Full clean campaign on seeds 4-6, then checks + report.
set -u
cd "$(dirname "$0")/.."
export PATH=/usr/sbin:$PATH
export PY=python3
export SEEDS="4 5 6"
export OUT=results_clean
mkdir -p "$OUT"
for t in t1 t2 t3; do
  echo "##### wave $t  $(date)"
  TOPO="$t" bash tools/run_clean.sh
done
echo "##### checks + report  $(date)"
for t in t1 t2 t3; do
  [[ -d "$OUT/$t" ]] && $PY tools/check_constants.py "$OUT/$t"
done
$PY analysis/report.py --results "$OUT" --out figures_clean
echo "##### clean campaign end  $(date)"
[[ -f "$OUT/failed.txt" ]] && cat "$OUT/failed.txt"
