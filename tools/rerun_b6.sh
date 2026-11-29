#!/usr/bin/env bash
# Re-run ONLY the B6 runs of results_rerun/ in place, with the feedback KeyError fix
# (see docs/FIXES-after-run.md, "KeyError in feedback after the re-run").
#   sudo ./tools/rerun_b6.sh            # log: results_rerun/rerun_b6.log
#   ./tools/rerun_b6.sh --list          # print the plan, the run count and the time, start nothing
# Resumable: each old B6 run dir is deleted just before its re-run; a re-run that finished gets a
# B6FIX flag next to DONE and is skipped when the script is started again.
# Steps:
#   1. every <topo>/<scenario>/B6/seed<N> of results_rerun/ (t1 S1 S2 S4 S8 S10 S11, t3 S12)
#   2. tools/check_constants.py results_rerun/t1
#   3. analysis/report.py --results results_rerun --out figures_rerun
set -u
cd "$(dirname "$0")/.."
PY="${PY:-./venv/bin/python}"
OUT=results_rerun
LIST=0
[[ "${1:-}" == "--list" ]] && LIST=1

PLAN=()      # "topo scenario seed"
for sd in "$OUT"/t*/S*/B6/seed*; do
  [[ -d "$sd" ]] || continue
  s=${sd##*seed}; sc=$(basename "$(dirname "$(dirname "$sd")")")
  topo=$(basename "$(dirname "$(dirname "$(dirname "$sd")")")")
  PLAN+=("$topo $sc $s")
done

n_t3=0
for r in "${PLAN[@]}"; do [[ "$r" == t3* ]] && n_t3=$((n_t3 + 1)); done
n_all=${#PLAN[@]}
n_t12=$((n_all - n_t3))
est_min=$(( (n_t12 * 23 + n_t3 * 35) / 10 ))      # 2.3 min per T1/T2 run, 3.5 min per T3 run
plan_msg="$n_all B6 runs to re-run ($n_t12 T1/T2 x 2.3 min + $n_t3 T3 x 3.5 min) = about $((est_min / 60)) h $((est_min % 60)) min"

if [[ $LIST == 1 ]]; then
  for r in "${PLAN[@]}"; do read -r t sc s <<< "$r"; echo "rerun $t $sc B6 seed $s"; done
  echo "$plan_msg"
  exit 0
fi

exec > >(tee -a "$OUT/rerun_b6.log") 2>&1
echo "##### rerun_b6 start $(date)  commit $(git rev-parse --short HEAD 2>/dev/null)"
echo "##### $plan_msg"

echo "##### 1. B6 runs $(date +%H:%M)"
i=0
for r in "${PLAN[@]}"; do
  read -r t sc s <<< "$r"
  i=$((i + 1))
  d="$OUT/$t/$sc/B6/seed$s"
  if [[ -e "$d/DONE" && -e "$d/B6FIX" ]]; then
    echo "=== [$i/$n_all] $t $sc B6 seed $s  already re-run, skipped ==="
    continue
  fi
  echo "=== [$i/$n_all] $t $sc B6 seed $s  $(date +%H:%M) ==="
  rm -rf "$d"
  if $PY run.py --topo "topos/$t.yaml" --scenario "$sc" --variant B6 --seed "$s" --out "$OUT" \
     && [[ -e "$d/DONE" ]]; then
    touch "$d/B6FIX"
  else
    echo "FAILED $t $sc B6 $s" >> "$OUT/failed_b6.txt"
  fi
done

echo "##### 2. checks $(date +%H:%M)"
$PY tools/check_constants.py "$OUT/t1"

echo "##### 3. report $(date +%H:%M)"
$PY analysis/report.py --results "$OUT" --out figures_rerun
chown -R "${SUDO_USER:-root}" "$OUT" figures_rerun 2>/dev/null
echo "##### rerun_b6 end $(date)"; cat "$OUT/failed_b6.txt" 2>/dev/null
