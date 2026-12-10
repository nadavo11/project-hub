---
name: speckit-research-explore
description: 'Lightweight exploratory research: bounded pilot, inspection or brainstorming
  with an objective, budget and observations (no formal protocol)'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Explore Skill

# Research: Explore

Run a **lightweight, exploratory** investigation: feature inspection, a small pilot, visualisation, brainstorming, failure analysis or an inexpensive diagnostic. Exploration generates hypotheses; it cannot confirm them. Do not write a formal protocol.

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

1. Before acting, write `FEATURE_DIR/exploration.md` from `.specify/extensions/research/templates/exploration-template.md`
   with only: **Objective** (one question), **Budget** (time/GPU/samples you will not exceed), **Configuration**
   (data, model, commit, seed). Keep it short.
2. Search the ProjectHub Research Log first when it exists
   (`python3 "$HUB_DIR/hub_mcp.py" call log_search '{"query": "..."}'`, or `data/log.json` read-only) and note
   related entries as `log#N`.
3. Do the exploration within the budget. Save real artifacts (plots, tables, failure cases) under `FEATURE_DIR/artifacts/`.
4. Fill **Observations** (measured, with numbers and artifact paths), **Interpretation** (clearly marked hypotheses),
   and **Candidate hypotheses** worth confirming.
5. If the findings would support a consequential claim (superiority, a paper-level result, a significant compute or
   method commitment), do not claim it: recommend escalating to confirmatory research
   (optionally add the invisible line `<!-- workflow: research confirmatory -->`).

## Next

To confirm a candidate hypothesis: `/speckit-research-specify` (or `/speckit-research-assess` if the direction itself is uncertain).
