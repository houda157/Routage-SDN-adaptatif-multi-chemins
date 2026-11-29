#!/usr/bin/env bash
# Steps 2-6 of the weekend plan in one unattended go (~10 h):
#   sudo ./tools/overnight.sh          # log: results/overnight.log
# 2 smoke again (fixed code) -> 3 full-length checks S1/S2/S4/S11 with PASS/FAIL lines
# -> 4 dataset + LightGBM -> 5 campaign T1, T2, T3 -> 6 analysis/report.py.
# It never stops on a FAIL (nobody is awake to adjust a constant): read the CHECK lines in
# the log; if one fails, fix the constant, delete the affected runs and run run_all.sh again.
set -u
cd "$(dirname "$0")/.."
PY=./venv/bin/python
exec > >(tee -a results/overnight.log) 2>&1
echo "##### overnight start $(date)"

# runs made before the 28/11 fixes would be skipped by run_all.sh (DONE flag): move them aside once
if [[ ! -e results/.campaign_started ]]; then
  mkdir -p results/pre_freeze
  for d in results/t1 results/t2 results/t3; do [[ -d $d ]] && mv "$d" results/pre_freeze/; done
  touch results/.campaign_started
fi

echo "##### 2. smoke $(date +%H:%M)"
./tools/smoke.sh

echo "##### 3. full-length checks $(date +%H:%M)"
# seed 1, default results/ dir: these ARE campaign runs, run_all.sh skips them later
for sv in S1:B6 S2:B0 S2:ECMP S2:B2 S4:B5 S11:B5 S11:B6; do
  $PY run.py --topo topos/t1.yaml --scenario "${sv%:*}" --variant "${sv#*:}" --seed 1
done
$PY tools/check_constants.py results/t1

echo "##### 4. LightGBM $(date +%H:%M)"
$PY ml/export_dataset.py && $PY ml/train.py || echo "TRAIN FAILED: B5-LGBM will behave like B5"
chown -R "${SUDO_USER:-root}" ml/data ml/model.pkl ml/model_card.json 2>/dev/null

echo "##### 5. campaign $(date +%H:%M)"
./run_all.sh
TOPO=t2 ./run_all.sh
TOPO=t3 ./run_all.sh

echo "##### 6. report $(date +%H:%M)"
$PY analysis/report.py
chown -R "${SUDO_USER:-root}" figures results 2>/dev/null
echo "##### overnight end $(date)"; cat results/failed.txt 2>/dev/null
