#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
set -e
python3 -c "import sklearn, joblib; print('sklearn', sklearn.__version__)"
python3 -m py_compile sdn_mp/feedback.py sdn_mp/learned_rtt.py tools/train_learned_rtt.py
python3 tools/train_learned_rtt.py --results results_rerun_full/aa381ce/t1 --out models/learned_rtt.joblib
