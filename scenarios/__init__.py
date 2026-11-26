"""Scenarios (owner: M4). One function per scenario from table 34 of the study.

A scenario gets a ScenarioContext and must:
  - start traffic with ctx.iperf(...), ctx.ping(...), ctx.attack(...)
  - schedule events with ctx.at(t, label, fn)
  - NOT sleep itself: run.py runs the clock and stops everything at the end.
All times are seconds from traffic start (t = 0). Measurement window =
[warmup_s, warmup_s + duration_s]; the main event is at event_t0_s.
"""
from .library import SCENARIOS  # noqa: F401
