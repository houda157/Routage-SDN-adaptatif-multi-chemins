#!/bin/bash
pkill -TERM -f 'rerun_full.sh'
pkill -TERM -f 'tee -a results_rerun_full'
pkill -TERM -f 'run.py --topo'
pkill -TERM -f 'sdn_mp.launch'
pkill -TERM -f 'probe_agent.py'
sleep 3
pkill -KILL -f 'run.py --topo' 2>/dev/null
pkill -KILL -f 'sdn_mp.launch' 2>/dev/null
pkill -KILL -f 'probe_agent.py' 2>/dev/null
mn -c >/dev/null 2>&1
echo '--- remaining ---'
ps -eo pid,args | grep -E 'run.py|sdn_mp.launch|probe_agent|rerun_full' | grep -v grep || echo none
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
d='results_rerun_full/nogit/t1/S3/B2/seed3'
if [ -d "$d" ] && [ ! -f "$d/DONE" ]; then rm -rf "$d"; echo "removed partial $d"; else echo "kept $d"; fi
