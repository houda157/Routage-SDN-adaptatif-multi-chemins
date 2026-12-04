#!/usr/bin/env bash
# Run the old feedback logic (p95/static predictor/min(n)) on the same seeds/model.
set -u
cd "$(dirname "$0")/.."
export PATH=/usr/sbin:$PATH
PY="${PY:-python3}"
OUT="${OUT:-results_ab}"
SEEDS="${SEEDS:-4 5 6}"
mkdir -p "$OUT"
LOG="$OUT/legacy_run.log"

clean() {
  pkill -f '[s]dn_mp.launch' 2>/dev/null || true
  pkill -f 'iperf3 -s' 2>/dev/null || true
  pkill -f 'hping3' 2>/dev/null || true
  mn -c >/dev/null 2>&1 || true
}

for s in $SEEDS; do
  echo "=== B6@legacy seed $s ===" | tee -a "$LOG"
  clean
  $PY run.py --topo topos/t1.yaml --scenario S11 --variant B6 \
    --seed "$s" --out "$OUT" --tag legacy --force \
    --set feedback.legacy_logic=true 2>&1 | tee -a "$LOG"
  clean
done
