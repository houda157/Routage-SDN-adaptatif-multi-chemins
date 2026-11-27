"""Scenarios (owner: M4). One function per scenario from table 34 of the study.

A scenario gets a ScenarioContext and must:
  - start traffic with ctx.iperf(...), ctx.ping(...), ctx.attack(...)
  - schedule events with ctx.at(t, label, fn)
  - NOT sleep itself: run.py runs the clock and stops everything at the end.
All times are seconds from traffic start (t = 0). Measurement window =
[warmup_s, warmup_s + duration_s]; the main event is at event_t0_s.

One file per owner, so branches never edit the same file:
  library.py   S1-S4, S8, S9, S12 (M4)     security.py  S5-S7 (M3)
  endpoint.py  S10, S11 feedback (M2)
Each optional module exports its own SCENARIOS dict; it overrides the TODO stubs here.
"""
import importlib

from .library import SCENARIOS  # noqa: F401

for _name in ("security", "endpoint"):
    try:
        SCENARIOS.update(importlib.import_module(f".{_name}", __name__).SCENARIOS)
    except ModuleNotFoundError as e:
        if e.name != f"{__name__}.{_name}":
            raise
