---
name: speckit-research-design
description: 'Design the experiment: baselines, controls, ablations, datasets, metrics,
  seeds, compute budget and stopping rules'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Design Skill

# Research: Design

Complete the experimental design section of `protocol.md`.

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

Fill the **Experimental design** section of `FEATURE_DIR/protocol.md`:

1. **Baselines**: the strongest fair comparisons (same data, budget, tuning effort). Justify each.
2. **Controls and ablations** that isolate the proposed mechanism.
3. **Datasets and splits**: exact versions/paths; how test data is kept unseen during development.
4. **Metrics**: definitions in LaTeX, direction (higher/lower is better), aggregation, and the statistical comparison
   (seeds, confidence intervals or tests).
5. **Configuration and reproducibility**: commit, environment, seeds, checkpoints, command lines.
6. **Compute budget** (GPU-hours, wall time) and **early-termination rules** (when to stop a failing campaign).
7. **Pilot**: the smallest experiment that checks the pipeline and assumptions.
8. **Run matrix**: a table of every run that will be executed.

## Next

`/speckit-research-review` before any expensive run.
