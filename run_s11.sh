#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
for v in B5 B6; do
  for s in 1 2 3; do
    echo "### $v seed$s ###"
    python3 run.py --scenario S11 --variant "$v" --seed "$s" --duration 160 --out results_s11_d160 2>&1 | tail -2
  done
done
