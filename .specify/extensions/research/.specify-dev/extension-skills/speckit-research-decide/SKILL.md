---
name: speckit-research-decide
description: Record an evidence-backed CONTINUE / ITERATE / NO-GO / INCONCLUSIVE verdict
  and file it in the ProjectHub Research Log
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Decide Skill

# Research: Decide and document

Turn the evaluation into a decision and preserve it in the Research Log.

## User Input

```text
$ARGUMENTS
```

## Feature directory

Resolve `FEATURE_DIR` once, in this order, and use it for every file below:

1. `$SPECIFY_FEATURE_DIRECTORY` if set (ProjectHub binds one per chat thread; never write outside it).
2. A directory the user names in the input (must be under `specs/`).
3. Otherwise (first command of a new study only) create `specs/<YYYYMMDD-HHMMSS>-<slug>/` with a 2–4 word
   kebab-case slug. Never reuse or overwrite another study's directory.

Do **not** write `.specify/feature.json` (other agents may be working in this repository). When you finish, you may add an
optional invisible line `<!-- workflow-spec: <FEATURE_DIR relative to the repository root> -->` (ProjectHub also binds a directory created during the turn automatically).

## Scientific rules (apply throughout)

- Label every claim as **measured**, **reported** (cite the source), **hypothesis** or **speculation**.
- Never change hypotheses, metrics, baselines or success criteria after seeing results; record changes as
  deviations with the reason and whether results were seen before the change.
- Report numbers exactly as measured with n, split and protocol. Never invent results or citations.
- A negative or inconclusive result is a successful outcome of a research task — report it plainly.

## Steps

1. Write `FEATURE_DIR/decision.md` from `.specify/extensions/research/templates/decision-template.md`: verdict
   (**CONTINUE**, **ITERATE**, **NO-GO** or **INCONCLUSIVE**), the evidence that decides it (criteria table from
   `results.md`), what we learned, limitations, deviations, and the single most informative next step.
2. **Research Log** (ProjectHub projects): follow the hub's Research Log protocol
   (`$HUB_DIR/docs/RESEARCH_LOG_PROTOCOL.md`). Search existing entries first; then file a new entry or revise the
   parent entry, by ending the reply with the hub's `log-json` block (the hub is the only writer). Map: execution
   status → `status`, criteria outcome → `evidence` (supported / contradicted / inconclusive / preliminary),
   verdict → `verdict`; link `protocol.md`, `results.md` and artifacts in `artifacts`. Negative results are filed too.
3. Outside ProjectHub, the `decision.md` file is the record.

## Next

A new study for the next step starts with `/speckit-research-specify` in a new feature directory.
