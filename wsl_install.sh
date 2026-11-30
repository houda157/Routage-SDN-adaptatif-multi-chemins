#!/bin/bash
set -x
exec > /tmp/wsl_install.log 2>&1

echo "=== apt-get update ==="
apt-get update -y

echo "=== install mininet + openvswitch + pip ==="
apt-get install -y mininet openvswitch-switch python3-pip iproute2 iptables procps net-tools

echo "=== pip install pulp lightgbm scikit-learn os-ken ==="
python3 -m pip install --break-system-packages -q pulp lightgbm scikit-learn os-ken 2>&1 | tail -20

echo "=== verify imports ==="
python3 -c "import mininet; print('mininet OK', mininet.__version__ if hasattr(mininet,'__version__') else '')"
python3 -c "import pulp; print('pulp OK')"
python3 -c "import lightgbm; print('lightgbm OK')"
python3 -c "import sklearn; print('sklearn OK')"
python3 -c "import os_ken; print('os_ken OK')"
python3 -c "import yaml; print('yaml OK')"
python3 -c "import networkx; print('networkx OK')"

echo "=== ovs modules ==="
lsmod | grep -i openvswitch || echo "no openvswitch module yet"
ls -la /dev/openvswitch 2>&1 || echo "no /dev/openvswitch yet"

echo "=== mininet version ==="
mn --version 2>&1 || true
