#!/bin/bash
pkill -TERM -f 'run_small_guard.sh'
pkill -TERM -f 'run_small_learned.sh'
pkill -TERM -f 'tee -a results_small'
pkill -TERM -f 'run.py --topo'
pkill -TERM -f 'sdn_mp.launch'
pkill -TERM -f 'probe_agent.py'
sleep 3
pkill -KILL -f 'run_small_guard.sh' 2>/dev/null
pkill -KILL -f 'run_small_learned.sh' 2>/dev/null
pkill -KILL -f 'run.py --topo' 2>/dev/null
pkill -KILL -f 'sdn_mp.launch' 2>/dev/null
pkill -KILL -f 'probe_agent.py' 2>/dev/null
mn -c >/dev/null 2>&1
echo '--- remaining ---'
ps -eo pid,args | grep -E 'run.py --topo|sdn_mp.launch|probe_agent|run_small' | grep -v grep || echo none
