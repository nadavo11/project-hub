---
name: hub-workflow
description: Choose the minimum sufficient workflow (Direct, Repair, Software spec, or exploratory/confirmatory Research) for a task, outside or inside ProjectHub. Use when starting a substantial task in a direct Copilot session, when unsure whether a request needs a specification or research protocol, or when asked which workflow/Spec Kit stage applies.
---

# Hub workflow selection

The policy is `workflows/governance/minimum-sufficient-process.instructions.md` in the ProjectHub repository
(installed as a global Copilot instruction). This skill only shows how to apply it outside ProjectHub chat, where
no router has already done it.

1. **Classify** with the same deterministic router that ProjectHub uses:

   ```bash
   python3 ~/project-hub/workflow_router.py route "<the user's request>" [--previous <mode>] [--project <repo>]
   ```

   It prints a `WORKFLOW: <MODE>` block with the stages that apply. Use `--json` for the full decision
   (mode, variant, mandatory-review triggers and reasons). Run it once per task, not once per follow-up.
2. **Direct** (the most common result): do the work and verify it. No spec, plan or task files and no approval gates.
3. **Repair**: reproduce → root cause → fix → regression check. Use `/speckit-bug-assess` only for substantial
   investigations.
4. **Software**: vanilla Spec Kit, `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`,
   skipping stages that add nothing. If the repository has no `.specify/`, ask once before running
   `python3 ~/project-hub/workflows/speckit.py init <repo>`.
5. **Research**:
   - exploratory: `/speckit-research-explore` (objective, budget, configuration, observations);
   - confirmatory: `/speckit-research-assess` → `specify` → `design` → `review` → `pilot` → `run` → `evaluate` →
     `decide`.
6. **Isolation**: when several agents share a repository, export `SPECIFY_FEATURE_NO_PERSIST=1` and your own
   `SPECIFY_FEATURE_DIRECTORY=specs/<timestamp>-<slug>`. Never edit another feature's directory or
   `.specify/feature.json`.
7. **Escalate** when the task proves bigger than its mode: say so in one line
   (`WORKFLOW-MODE: <mode> — <reason>`) and continue in the heavier mode. Never de-escalate a mandatory review
   (destructive operation, migration, security, public API, methodology or large-compute change).
