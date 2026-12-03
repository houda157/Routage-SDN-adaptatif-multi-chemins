#!/usr/bin/env bash
# Flash-crowd check of the mitigation guards (protect_services, two_way_veto; see
# docs/FIXES-after-run.md, "Flash crowd: mitigation guards"): T1, S3 (flash crowd, must NOT be
# limited) and S4 (UDP flood, must still be limited), variants B5 and B6, seeds 1 2 3 = 12 runs.
#   sudo ./tools/rerun_crowd.sh          # log: results_rerun_crowd/rerun_crowd.log
#   ./tools/rerun_crowd.sh --list        # print the plan, the run count and the time, start nothing
# Writes ONLY to results_rerun_crowd/ and figures_rerun_crowd/ (results_after_run/, figures/,
# results_rerun/, figures_rerun/ are not touched).
# Resumable like run_all.sh: run.py skips a run whose DONE flag exists.
# Steps:
#   1. the 12 runs
#   2. tools/check_constants.py results_rerun_crowd/t1
#   3. analysis/report.py --results results_rerun_crowd --out figures_rerun_crowd
set -u
cd "$(dirname "$0")/.."
PY="${PY:-./venv/bin/python}"
OUT=results_rerun_crowd
FIG=figures_rerun_crowd
LIST=0
[[ "${1:-}" == "--list" ]] && LIST=1

PLAN=()      # "topo scenario variant seed"
for sc in S3 S4; do
  for v in B5 B6; do
    for s in 1 2 3; do
      PLAN+=("t1 $sc $v $s")
    done
  done
done
n_all=${#PLAN[@]}
est_min=$(( n_all * 23 / 10 ))                    # 2.3 min per T1 run
plan_msg="$n_all runs (T1 x 2.3 min) = about $((est_min / 60)) h $((est_min % 60)) min"

if [[ $LIST == 1 ]]; then
  for r in "${PLAN[@]}"; do echo "run $r"; done
  echo "$plan_msg"
  exit 0
fi

mkdir -p "$OUT"
exec > >(tee -a "$OUT/rerun_crowd.log") 2>&1
echo "##### rerun_crowd start $(date)  commit $(git rev-parse --short HEAD 2>/dev/null)"
echo "##### $plan_msg"

echo "##### 1. runs $(date +%H:%M)"
i=0
for r in "${PLAN[@]}"; do
  read -r t sc v s <<< "$r"
  i=$((i + 1))
  echo "=== [$i/$n_all] $t $sc $v seed $s  $(date +%H:%M) ==="
  $PY run.py --topo "topos/$t.yaml" --scenario "$sc" --variant "$v" --seed "$s" --out "$OUT" \
    || echo "FAILED $t $sc $v $s" >> "$OUT/failed.txt"
done

echo "##### 2. checks $(date +%H:%M)"
$PY tools/check_constants.py "$OUT/t1"

echo "##### 3. report $(date +%H:%M)"
$PY analysis/report.py --results "$OUT" --out "$FIG"
chown -R "${SUDO_USER:-root}" "$OUT" "$FIG" 2>/dev/null
echo "##### rerun_crowd end $(date)"; cat "$OUT/failed.txt" 2>/dev/null
