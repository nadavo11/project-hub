---
name: hub-workflow
description: Choose the minimum sufficient workflow (Direct, Repair, Software spec, or exploratory/confirmatory Research) for a task, outside or inside ProjectHub. Use when starting a substantial task in a direct Copilot session, when unsure whether a request needs a specification or research protocol, or when asked which workflow/Spec Kit stage applies.
---

# Minimum Sufficient Process

Policy: `workflows/governance/minimum-sufficient-process.instructions.md` in the ProjectHub repository.
Decide yourself, once per task, from the context you already have (no router, no classification agent):

1. **Explicit command or preference wins** (`/speckit-*`, a selected mode, "just do it", "spec it first").
2. **Continue** an existing spec/protocol when the request belongs to it; never open a second one.
3. **Structure only for clear benefit:**
   - *Repair* (cause unknown): reproduce → root cause → fix → regression check (`/speckit-bug-assess` only for
     substantial investigations).
   - *Software* (new subsystem, persistent schema/API, real compatibility risk): `/speckit-specify` →
     `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`, skipping stages that add nothing. If the
     repository has no `.specify/`, ask once before `python3 ~/project-hub/workflows/speckit.py init <repo>`.
   - *Research*: exploratory `/speckit-research-explore` (objective, budget, configuration, observations);
     confirmatory `/speckit-research-assess` → `specify` → `design` → `review` → `pilot` → `run` → `evaluate` →
     `decide`.
4. **Unsure and it matters?** Ask one concise question.
5. **Otherwise Direct:** execute, verify, report. No spec, plan or task files.

Do not label the workflow in the reply. Optional invisible telemetry: `<!-- workflow: <mode> -->`.
When several agents share a repository, export `SPECIFY_FEATURE_NO_PERSIST=1` and your own
`SPECIFY_FEATURE_DIRECTORY=specs/<timestamp>-<slug>`; never edit another feature's directory.
