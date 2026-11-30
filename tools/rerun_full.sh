#!/usr/bin/env bash
# Full re-run after the review fixes (branch fix/talel-points): feedback attribution, rate limit,
# LP capacity repair, detector scores logged every cycle, warm-up 10 s.
#   sudo ./tools/rerun_full.sh           # log: results_rerun_full/<commit>/rerun_full.log
#   ./tools/rerun_full.sh --list         # print the plan, the run count and the time, start nothing
# Writes ONLY to results_rerun_full/<commit>/ and figures_rerun_full/<commit>/ (<commit> = short
# hash of HEAD, so runs of different code never mix). results_after_run/, results_rerun*/ and
# figures/ are only READ.
# Resumable like run_all.sh: run.py skips a run whose DONE flag exists.
# Steps:
#   0. copy (not move) the B0 and ECMP runs of the campaign (results_after_run/t1,t2,t3): neither
#      variant uses any changed module (no reoptimize, no detector action, no feedback), so they
#      are not re-run. They keep their own meta.json (warm-up 20 s): metrics read it per run.
#   1. wave 1: T1, S1-S12, every variant except B0 and ECMP
#   2. wave 2: T2, S1 S2 S4 S8, B4 B5 B6
#   3. wave 3: T3 timing (S12), B2 and B2-LP
#   4. tools/check_constants.py on each topology, then analysis/report.py
# Mininet is NOT kept up between the variants of one scenario: run.py builds the network, the
# controller and the agents in one process per run and tears everything down at the end, so
# sharing a network would mean restructuring run.py (state left in OVS tables, queues and netem
# between runs). Each run starts from a clean Mininet, as in the campaign.
set -u
cd "$(dirname "$0")/.."
PY="${PY:-./venv/bin/python}"
SEEDS="${SEEDS:-1 2 3}"
COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
OUT="results_rerun_full/$COMMIT"
FIG="figures_rerun_full/$COMMIT"
SRC=results_after_run
LIST=0
[[ "${1:-}" == "--list" ]] && LIST=1

W1_VARIANTS="B1 B2 B2-LP B3 B4 B5 B5-LGBM B6"
PLAN=()      # "topo scenario variant seed"
for sc in S1 S2 S3 S4 S5 S6 S7 S8 S9 S10 S11 S12; do
  for v in $W1_VARIANTS; do
    for s in $SEEDS; do PLAN+=("t1 $sc $v $s"); done
  done
done
n1=${#PLAN[@]}
for sc in S1 S2 S4 S8; do
  for v in B4 B5 B6; do
    for s in $SEEDS; do PLAN+=("t2 $sc $v $s"); done
  done
done
n2=$(( ${#PLAN[@]} - n1 ))
for v in B2 B2-LP; do
  for s in $SEEDS; do PLAN+=("t3 S12 $v $s"); done
done
n3=$(( ${#PLAN[@]} - n1 - n2 ))
n_all=${#PLAN[@]}
est_min=$(( (n1 + n2) * 23 / 10 + n3 * 3 ))      # 2.3 min per T1/T2 run, ~3 min per T3 run
plan_msg="$n_all runs (wave 1 T1: $n1, wave 2 T2: $n2, wave 3 T3: $n3) = about $((est_min / 60)) h $((est_min % 60)) min"

if [[ $LIST == 1 ]]; then
  for r in "${PLAN[@]}"; do echo "run $r"; done
  echo "copy B0 and ECMP runs from $SRC/{t1,t2,t3} into $OUT"
  echo "$plan_msg  -> $OUT"
  exit 0
fi

mkdir -p "$OUT"
exec > >(tee -a "$OUT/rerun_full.log") 2>&1
echo "##### rerun_full start $(date)  commit $COMMIT"
echo "##### $plan_msg"

echo "##### 0. copy B0 / ECMP from $SRC $(date +%H:%M)"
for t in t1 t2 t3; do
  for d in "$SRC/$t"/*/B0 "$SRC/$t"/*/ECMP; do
    [[ -d "$d" ]] || continue
    rel="${d#$SRC/}"
    if [[ -e "$OUT/$rel" ]]; then echo "keep $OUT/$rel"; continue; fi
    mkdir -p "$(dirname "$OUT/$rel")"
    cp -a "$d" "$OUT/$rel" && echo "copied $rel"
  done
done

wave() {   # $1 = first index, $2 = count, $3 = label
  echo "##### $3 $(date +%H:%M)"
  local i
  for ((i = $1; i < $1 + $2; i++)); do
    read -r t sc v s <<< "${PLAN[$i]}"
    echo "=== [$((i + 1))/$n_all] $t $sc $v seed $s  $(date +%H:%M) ==="
    $PY run.py --topo "topos/$t.yaml" --scenario "$sc" --variant "$v" --seed "$s" --out "$OUT" \
      || echo "FAILED $t $sc $v $s" >> "$OUT/failed.txt"
  done
}
wave 0 "$n1" "1. wave 1: T1 S1-S12, $W1_VARIANTS"
wave "$n1" "$n2" "2. wave 2: T2 S1 S2 S4 S8, B4 B5 B6"
wave $((n1 + n2)) "$n3" "3. wave 3: T3 S12 timing, B2 B2-LP"

echo "##### 4. checks + report $(date +%H:%M)"
for t in t1 t2 t3; do
  [[ -d "$OUT/$t" ]] && $PY tools/check_constants.py "$OUT/$t"
done
$PY analysis/report.py --results "$OUT" --out "$FIG"
chown -R "${SUDO_USER:-root}" "$OUT" "$FIG" 2>/dev/null
echo "##### rerun_full end $(date)"; cat "$OUT/failed.txt" 2>/dev/null
