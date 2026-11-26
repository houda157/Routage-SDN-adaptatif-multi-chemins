"""SDN adaptive multipath routing (Projet 11, GL3 Reseaux).

Layout:
  - Pure logic (no Ryu, no Mininet, runs on Windows/WSL):
      config, topo, telemetry, paths, cost, optimizer, guard,
      detector, risk, mitigation, feedback, pipeline, logger
  - Ryu glue (needs Linux + OVS to run): app.py, compat.py
"""
