"""End-to-end feedback (owner: M2) - variant B6, study sections 7 and 21.

TODO (M2, Saturday):
  - agent.py on each legit host measures RTT p95, loss, goodput every probe_interval_s
    and sends JSON lines to the controller (UDP or a file the controller tails).
  - here: compare observed RTT with the RTT predicted from link delays + queueing,
    robust z-score with MAD, and raise the uncertainty U_e (q_e down) on links of
    degraded paths. NEVER trigger mitigation from feedback alone.
For now: no-op, so B6 == B5 until this is implemented.
"""


def apply(state, mem, cfg):
    return state
