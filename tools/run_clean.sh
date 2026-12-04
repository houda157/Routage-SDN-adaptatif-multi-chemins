#!/usr/bin/env bash
# Clean campaign: same plan as run_all.sh, seeds 4-6 (never seen by ml/model.pkl,
# which was trained on seeds 1-3), written to results_clean/.
set -u
cd "$(dirname "$0")/.."
PY="${PY:-python3}"
SEEDS="${SEEDS:-4 5 6}"
TOPO="${TOPO:-t1}"
OUT="${OUT:-results_clean}"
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
  t3)
    declare -A PLAN=(
      [S12]="B0 ECMP B2 B4 B6"
    ) ;;
  *) echo "unknown TOPO=$TOPO (t1, t2, t3)"; exit 1 ;;
esac
mkdir -p "$OUT"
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
      pkill -f '[s]dn_mp.launch' 2>/dev/null || true
      pkill -f 'iperf3 -s' 2>/dev/null || true
      pkill -f 'hping3' 2>/dev/null || true
      mn -c >/dev/null 2>&1 || true
      $PY run.py --topo "topos/$TOPO.yaml" --scenario "$sc" --variant "$v" --seed "$s" \
        --out "$OUT" || echo "FAILED $TOPO $sc $v $s" >> "$OUT/failed.txt"
      pkill -f '[s]dn_mp.launch' 2>/dev/null || true
      pkill -f 'iperf3 -s' 2>/dev/null || true
    done
  done
done
