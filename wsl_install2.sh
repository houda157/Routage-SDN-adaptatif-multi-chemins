#!/bin/bash
set -x
echo "=== pulp ==="
python3 -m pip install --break-system-packages --ignore-installed pulp 2>&1 | tail -3
echo "=== os-ken ==="
python3 -m pip install --break-system-packages --ignore-installed os-ken 2>&1 | tail -3
echo "=== networkx ==="
python3 -m pip install --break-system-packages networkx 2>&1 | tail -3
echo "=== verify all imports ==="
python3 -c "import pulp, lightgbm, sklearn, os_ken, networkx, yaml; print('ALL IMPORTS OK')"
echo "=== ovs device ==="
ls -la /dev/openvswitch 2>&1 || echo "no /dev/openvswitch"
echo "=== ovs-vswitchd ==="
which ovs-vswitchd ovsdb-server ovs-ofctl 2>&1 || echo "no ovs binaries"
