#!/bin/bash
set +e
echo "=== whoami ==="; whoami
echo "=== python3 ==="; python3 --version
echo "=== mininet py ==="; python3 -c 'import mininet; print("mininet py OK")'
echo "=== mn binary ==="; which mn || echo "no mn"
echo "=== ovs bin ==="; which ovs-vswitchd ovs-ofctl || echo "no ovs bin"
echo "=== os-ken ==="; python3 -c 'import os_ken; print("os_ken OK")' || echo "no os_ken"
echo "=== ryu ==="; python3 -c 'import ryu; print("ryu OK")' || echo "no ryu"
echo "=== pulp ==="; python3 -c 'import pulp; print("pulp OK")' || echo "no pulp"
echo "=== lightgbm ==="; python3 -c 'import lightgbm; print("lightgbm OK")' || echo "no lightgbm"
echo "=== scikit-learn ==="; python3 -c 'import sklearn; print("sklearn OK")' || echo "no sklearn"
echo "=== repo ==="; ls -d "/mnt/c/Users/HP/rx project/Routage-SDN-adaptatif-multi-chemins" || echo "no repo"
