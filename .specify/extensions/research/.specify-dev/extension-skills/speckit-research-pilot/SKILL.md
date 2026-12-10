---
name: speckit-research-pilot
description: Run the smallest informative experiment that checks the pipeline and
  the protocol's assumptions
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Pilot Skill

# Research: Pilot

Run the protocol's pilot: the smallest experiment that validates the pipeline, measurements and assumptions. A pilot is not evidence for the hypothesis.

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

1. Run exactly the pilot defined in `protocol.md` (long jobs: run them in the background with a log and an exit-code
   file; in ProjectHub use `hubctl.py run` and register a wake-up instead of polling).
2. Write `FEATURE_DIR/pilot.md`: what ran (commands, commit, seeds), sanity checks (baseline reproduces reported
   numbers? metrics in range? no leakage?), runtime/cost per run, and problems found.
3. Decide: proceed to the full run, or fix the protocol (as a recorded deviation) and re-pilot. Do not interpret pilot
   effect sizes as results.

## Next

`/speckit-research-run`.
