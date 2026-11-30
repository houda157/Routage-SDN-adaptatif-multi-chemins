#!/bin/bash
cd '/mnt/c/Users/HP/rx project/Routage-SDN-adaptatif-multi-chemins'
python3 -m pip install --break-system-packages -q pytest pandas matplotlib psutil 2>&1 | tail -5
python3 -c "import pytest,pandas,matplotlib,psutil; print('test deps OK')"
python3 -m pytest -q tests > /tmp/wsl_pytest.log 2>&1
echo "EXIT=$?"
tail -6 /tmp/wsl_pytest.log
