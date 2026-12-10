---
name: speckit-research-evaluate
description: 'Evaluate results against the pre-registered criteria: quantitative tables,
  qualitative examples and failure analysis'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Evaluate Skill

# Research: Evaluate

Compare the measured results with the criteria fixed in `protocol.md`.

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

Complete `FEATURE_DIR/results.md` from `.specify/extensions/research/templates/results-template.md`:

1. **Quantitative results** computed from the raw run outputs (never retyped from memory), with n, split, seeds and
   variance; the baseline in the same table.
2. **Criteria check**: each pre-registered success / falsification criterion → MET / NOT MET / INCONCLUSIVE, with
   the number that decides it.
3. **Qualitative examples**: representative successes *and* failures (real images/files under `artifacts/`).
4. **Failure analysis**: where and why the method fails; which alternative explanations remain.
5. Keep observations, interpretations and speculation in separate, labelled paragraphs. Exploratory analyses added
   after seeing results are allowed but must be labelled *post-hoc*.

## Next

`/speckit-research-decide`.
