#!/usr/bin/env bash
# Controlled S11 A/B: same model, same seeds, static vs queue-aware RTT prediction.
# B5 is the no-feedback control. B6@static sets queue_pkt_bytes=0 (old static predictor).
set -u
cd "$(dirname "$0")/.."
export PATH=/usr/sbin:$PATH
PY="${PY:-python3}"
OUT="${OUT:-results_ab}"
SEEDS="${SEEDS:-4 5 6}"
mkdir -p "$OUT"
LOG="$OUT/ab_run.log"

clean() {
  pkill -f '[s]dn_mp.launch' 2>/dev/null || true
  pkill -f 'iperf3 -s' 2>/dev/null || true
  pkill -f 'hping3' 2>/dev/null || true
  mn -c >/dev/null 2>&1 || true
}

run_one() {
  variant="$1"; tag="$2"; seed="$3"; shift 3
  echo "=== $variant${tag:+@$tag} seed $seed  $(date +%H:%M:%S) ===" | tee -a "$LOG"
  clean
  if [[ -n "$tag" ]]; then
    $PY run.py --topo topos/t1.yaml --scenario S11 --variant "$variant" \
      --seed "$seed" --out "$OUT" --tag "$tag" --force "$@" 2>&1 | tee -a "$LOG"
  else
    $PY run.py --topo topos/t1.yaml --scenario S11 --variant "$variant" \
      --seed "$seed" --out "$OUT" --force "$@" 2>&1 | tee -a "$LOG"
  fi
  clean
}

for s in $SEEDS; do
  run_one B5 "" "$s"
  run_one B6 static "$s" --set feedback.queue_pkt_bytes=0
  run_one B6 queue "$s"
done

echo "=== A/B done  $(date +%H:%M:%S) ===" | tee -a "$LOG"
