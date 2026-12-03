#!/usr/bin/env bash
# Re-run, with the fixes-after-run code, ONLY the variants that use the detector
# (B3, B4, B5, B5-LGBM, B6) for every topo/scenario/variant/seed that exists in
# results_after_run/. See docs/FIXES-after-run.md.
#   sudo ./tools/rerun_detector.sh          # log: results_rerun/rerun.log
#   ./tools/rerun_detector.sh --list        # print the plan, the run count and the time, start nothing
# Resumable like run_all.sh: run.py skips a run whose DONE flag exists, so it can be stopped
# (Ctrl-C) and started again at any time.
# Steps:
#   0. copy the runs that do NOT use the detector (B0, ECMP, B1, B2, B2-LP) unchanged from
#      results_after_run/ (and gunzip their controller.jsonl): the final report has everything
#   1. seed-1 checks first: S1 B6, S4 B5, S11 B6 (+ S11 B5 as reference) -> tools/check_constants.py
#   2. every other detector run
#   3. the non-detector runs whose cycles failed with OverflowError in phi3 (fix 5): re-run, not
#      copied. Last in the plan, so a campaign already started is not disturbed.
#   4. analysis/report.py --results results_rerun --out figures_rerun
set -u
cd "$(dirname "$0")/.."
PY="${PY:-./venv/bin/python}"
SRC=results_after_run
OUT=results_rerun
DETECTOR_VARIANTS=" B3 B4 B5 B5-LGBM B6 "
# runs without detector that logged "cycle failed: OverflowError('math range error')"
OVERFLOW=("t3 S12 B2 1" "t3 S12 B2 3" "t3 S12 ECMP 1")
LIST=0
[[ "${1:-}" == "--list" ]] && LIST=1

# ---- plan: every <topo>/<scenario>/<variant>/seed<N> of results_after_run (smoke, pre_freeze,
# manual are not campaign runs) ----
RERUN=()     # "topo scenario variant seed"
COPY=()      # "topo/scenario/variant"
for vdir in "$SRC"/t*/S*/*/; do
  vdir=${vdir%/}
  v=$(basename "$vdir"); sc=$(basename "$(dirname "$vdir")"); topo=$(basename "$(dirname "$(dirname "$vdir")")")
  if [[ "$DETECTOR_VARIANTS" == *" $v "* ]]; then
    for sd in "$vdir"/seed*; do
      [[ -d "$sd" ]] && RERUN+=("$topo $sc $v ${sd##*seed}")
    done
  else
    COPY+=("$topo/$sc/$v")
  fi
done

# seed-1 checks go first
FIRST=("t1 S1 B6 1" "t1 S4 B5 1" "t1 S11 B6 1" "t1 S11 B5 1")
REST=()
for r in "${RERUN[@]}"; do
  skip=0
  for f in "${FIRST[@]}"; do [[ "$r" == "$f" ]] && skip=1; done
  [[ $skip == 0 ]] && REST+=("$r")
done

n_t3=0
for r in "${RERUN[@]}" "${OVERFLOW[@]}"; do [[ "$r" == t3* ]] && n_t3=$((n_t3 + 1)); done
n_all=$(( ${#RERUN[@]} + ${#OVERFLOW[@]} ))
n_t12=$((n_all - n_t3))
est_min=$(( (n_t12 * 23 + n_t3 * 35) / 10 ))      # 2.3 min per T1/T2 run, 3.5 min per T3 run
plan_msg="$n_all runs to re-run ($n_t12 T1/T2 x 2.3 min + $n_t3 T3 x 3.5 min) = about $((est_min / 60)) h $((est_min % 60)) min; ${#COPY[@]} variant dirs copied unchanged except ${#OVERFLOW[@]} overflow runs"

if [[ $LIST == 1 ]]; then
  for r in "${FIRST[@]}" "${REST[@]}" "${OVERFLOW[@]}"; do echo "rerun $r"; done
  for c in "${COPY[@]}"; do echo "copy  $c"; done
  echo "$plan_msg"
  exit 0
fi

mkdir -p "$OUT"
exec > >(tee -a "$OUT/rerun.log") 2>&1
echo "##### rerun_detector start $(date)  commit $(git rev-parse --short HEAD 2>/dev/null)"
echo "##### $plan_msg"

echo "##### 0. copy the runs without detector $(date +%H:%M)"
for c in "${COPY[@]}"; do
  if [[ ! -d "$OUT/$c" ]]; then
    mkdir -p "$(dirname "$OUT/$c")"
    cp -r "$SRC/$c" "$OUT/$c"
  fi
done
find "$OUT" -name 'controller.jsonl.gz' | while read -r gz; do
  [[ -e "${gz%.gz}" ]] || gunzip -k "$gz"
done

one() {   # topo scenario variant seed
  echo "=== [$((++i))/$n_all] $1 $2 $3 seed $4  $(date +%H:%M) ==="
  $PY run.py --topo "topos/$1.yaml" --scenario "$2" --variant "$3" --seed "$4" --out "$OUT" \
    || echo "FAILED $1 $2 $3 $4" >> "$OUT/failed.txt"
}
i=0

echo "##### 1. seed-1 checks $(date +%H:%M)"
for r in "${FIRST[@]}"; do
  # shellcheck disable=SC2086
  one $r
done
$PY tools/check_constants.py "$OUT/t1"

echo "##### 2. other detector runs $(date +%H:%M)"
for r in "${REST[@]}"; do
  # shellcheck disable=SC2086
  one $r
done

echo "##### 3. overflow runs without detector $(date +%H:%M)"
for r in "${OVERFLOW[@]}"; do
  read -r t sc v s <<< "$r"
  d="$OUT/$t/$sc/$v/seed$s"
  # step 0 copied the old run (it has controller.jsonl.gz, a fresh run does not): replace it
  [[ -e "$d/controller.jsonl.gz" ]] && rm -rf "$d"
  # shellcheck disable=SC2086
  one $r
done

echo "##### 4. report $(date +%H:%M)"
$PY analysis/report.py --results "$OUT" --out figures_rerun
chown -R "${SUDO_USER:-root}" "$OUT" figures_rerun 2>/dev/null
echo "##### rerun_detector end $(date)"; cat "$OUT/failed.txt" 2>/dev/null
