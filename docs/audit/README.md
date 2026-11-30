# Audit working notes (persistent reasoning)

This folder keeps the **reasoning trail** so it survives context compaction. The main
point-by-point audit is `docs/AUDIT_point_par_point.md`; this folder holds the working detail.

| File | Content |
|---|---|
| `00_WORKLOG.md` | Chronological log: commands run, observations, decisions, corrections. |
| `01_PROBLEMS.md` | Numbered backlog to treat **one by one** (status, evidence, next action). |
| `02_FEEDBACK_S11.md` | Deep dive on B6/feedback: root causes, simulations, chosen design, open issues. |
| `03_ML_DATA.md` | Dataset regeneration, old vs new model, calibration, limitations. |

## How we work
- One problem at a time, in `01_PROBLEMS.md` order.
- Any non-trivial assumption or rejected approach is written here **before** moving on.
- Numbers are copied from actual command output, not from memory.
- Nothing committed/changed in the repo is left undocumented in `00_WORKLOG.md`.

## Ground rules / environment facts
- Windows, Python 3.13.11. No Mininet/root → `run.py`, `topos/build.py`, `sdn_mp/launch.py`,
  `sdn_mp/app.py` **cannot run here**. Only logic, replay, analysis, ML, tests.
- `pulp` was missing; installed `3.3.2` during this session (declared dependency).
- `results_after_run/` logs are gzip (`controller.jsonl.gz`); analysis now reads them directly.
- `raddr`/paths used in this session: repo root `C:\Users\HP\rx project\Routage-SDN-adaptatif-multi-chemins`;
  temp working dir `C:\Users\HP\AppData\Local\Temp\opencode`.
