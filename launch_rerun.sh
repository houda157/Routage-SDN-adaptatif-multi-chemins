#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
export PY=python3
git config --global --add safe.directory "$PWD" 2>/dev/null
OUT="results_rerun_full/$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
mkdir -p "$OUT"
date +%s > "$OUT/.start"
setsid nohup bash tools/rerun_full.sh >/dev/null 2>&1 &
echo "launched pid $! out=$OUT"
