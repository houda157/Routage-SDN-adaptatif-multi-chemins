#!/usr/bin/env bash
# One-time setup on the LINUX machine (Ubuntu 22.04 recommended, 20.04 works). From the repo root:
#   ./install.sh
set -e
sudo apt-get update
sudo apt-get install -y mininet openvswitch-switch iperf3 hping3 python3-venv python3-pip git
sudo systemctl enable --now openvswitch-switch || sudo service openvswitch-switch start
# The venv must see the system Mininet package -> --system-site-packages
python3 -m venv --system-site-packages venv
./venv/bin/pip install --upgrade pip wheel
./venv/bin/pip install -r requirements.txt
echo
echo "== Check 1: controller framework"
PYTHONPATH=. ./venv/bin/python -c "import sdn_mp.compat as c; print('framework:', c.FRAMEWORK)"
echo "== Check 2: unit tests"
./venv/bin/python -m pytest -q tests
echo
echo "== Check 3 (manual, two terminals):"
echo "  terminal 1:  PYTHONPATH=. ./venv/bin/python -m sdn_mp.launch --variant B0"
echo "  terminal 2:  sudo ./venv/bin/python -m topos.build --check     (must print 0% dropped)"
echo "== Then one real run:"
echo "  sudo ./venv/bin/python run.py --scenario S2 --variant B0 --seed 1"
