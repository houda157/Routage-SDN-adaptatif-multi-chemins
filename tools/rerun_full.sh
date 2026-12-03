#!/usr/bin/env bash
# Re-run of the review fixes (branch fix/talel-points): feedback attribution, rate limit,
# LP capacity repair, detector scores logged every cycle, warm-up 10 s.
#   sudo ./tools/rerun_full.sh           # log: results_rerun_full/<commit>/rerun_full.log
#   ./tools/rerun_full.sh --list         # print the plan, the run count and the time, start nothing
# The plan is EXACTLY the set of runs of the corrected campaign (results_after_run/t1, t2, t3:
# every <topo>/<scenario>/<variant>/seed<n> with a DONE flag; smoke/, pre_freeze/ and manual/ are
# not part of it), minus B0 and ECMP, which are copied instead. Nothing else is run.
# Writes ONLY to results_rerun_full/<commit>/ and figures_rerun_full/<commit>/ (<commit> = short
# hash of HEAD, so runs of different code never mix). results_after_run/ is only READ.
# Resumable like run_all.sh: run.py skips a run whose DONE flag exists.
# Steps:
#   0. copy (not move) the campaign's B0 and ECMP runs: neither variant uses any changed module
#      (no reoptimize, no detector action, no feedback). They keep their own meta.json
#      (warm-up 20 s): metrics read it per run.
#   1. wave 1: the campaign's T1 runs     2. wave 2: its T2 runs     3. wave 3: its T3 runs
#   4. tools/check_constants.py on each topology, then analysis/report.py
# Mininet is NOT kept up between the variants of one scenario: run.py builds the network, the
# controller and the agents in one process per run and tears everything down at the end, so
# sharing a network would mean restructuring run.py (state left in OVS tables, queues and netem
# between runs). Each run starts from a clean Mininet, as in the campaign.
set -u
cd "$(dirname "$0")/.."
PY="${PY:-./venv/bin/python}"
COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
OUT="results_rerun_full/$COMMIT"
FIG="figures_rerun_full/$COMMIT"
SRC=results_after_run
LIST=0
[[ "${1:-}" == "--list" ]] && LIST=1

declare -A N=() MIN_PER_RUN=([t1]=23 [t2]=23 [t3]=30)   # tenths of a minute per run
PLAN=()      # "topo scenario variant seed", in topo / scenario / variant / seed order
for t in t1 t2 t3; do
  while IFS= read -r done_flag; do
    rel="${done_flag#$SRC/}"                         # t1/S4/B5/seed2/DONE
    IFS=/ read -r topo sc v seed _ <<< "$rel"
    [[ "$v" == "B0" || "$v" == "ECMP" ]] && continue
    PLAN+=("$topo $sc $v ${seed#seed}")
    N[$topo]=$(( ${N[$topo]:-0} + 1 ))
  done < <(find "$SRC/$t" -mindepth 4 -maxdepth 4 -name DONE 2>/dev/null | sort -V)
done
n_all=${#PLAN[@]}
est() { local m=$(( $1 * $2 / 10 )); echo "$((m / 60)) h $((m % 60)) min"; }
total=0
for t in t1 t2 t3; do total=$(( total + ${N[$t]:-0} * ${MIN_PER_RUN[$t]} )); done
plan_msg="$n_all runs: wave 1 T1 ${N[t1]:-0} (~$(est "${N[t1]:-0}" 23)), wave 2 T2 ${N[t2]:-0} (~$(est "${N[t2]:-0}" 23)), wave 3 T3 ${N[t3]:-0} (~$(est "${N[t3]:-0}" 30)); total ~$(est "$total" 1)"

if [[ $LIST == 1 ]]; then
  for r in "${PLAN[@]}"; do echo "run $r"; done
  echo "copy B0 and ECMP runs from $SRC/{t1,t2,t3} into $OUT"
  echo "$plan_msg  -> $OUT"
  exit 0
fi
if [[ $n_all == 0 ]]; then echo "no campaign runs found under $SRC"; exit 1; fi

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

i=0
for wave_topo in t1 t2 t3; do
  echo "##### wave $wave_topo: ${N[$wave_topo]:-0} runs $(date +%H:%M)"
  for r in "${PLAN[@]}"; do
    read -r t sc v s <<< "$r"
    [[ "$t" == "$wave_topo" ]] || continue
    i=$((i + 1))
    echo "=== [$i/$n_all] $t $sc $v seed $s  $(date +%H:%M) ==="
    $PY run.py --topo "topos/$t.yaml" --scenario "$sc" --variant "$v" --seed "$s" --out "$OUT" \
      || echo "FAILED $t $sc $v $s" >> "$OUT/failed.txt"
  done
done

echo "##### 4. checks + report $(date +%H:%M)"
for t in t1 t2 t3; do
  [[ -d "$OUT/$t" ]] && $PY tools/check_constants.py "$OUT/$t"
done
$PY analysis/report.py --results "$OUT" --out "$FIG"
chown -R "${SUDO_USER:-root}" "$OUT" "$FIG" 2>/dev/null
echo "##### rerun_full end $(date)"; cat "$OUT/failed.txt" 2>/dev/null
