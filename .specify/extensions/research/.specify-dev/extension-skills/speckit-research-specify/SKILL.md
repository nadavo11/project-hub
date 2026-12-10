---
name: speckit-research-specify
description: 'Write the research specification: question, hypothesis, inputs/outputs
  and falsification criteria fixed before results are seen'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Specify Skill

# Research: Specify

Write the scientific specification (the first half of the pre-registered protocol). This is not a software spec: completion means the question is answered, not that code exists.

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

Create or update `FEATURE_DIR/protocol.md` from `.specify/extensions/research/templates/protocol-template.md`, filling:

1. **Motivation** and **Research question** (one sentence, answerable).
2. **Lineage**: Research Log entries (`log#N`) and prior art this builds on.
3. **Hypothesis** H1 and the null/alternative, with the mechanism you expect and why.
4. **Inputs and outputs** of the method under test (data, shapes, units).
5. **Success criteria** and **Falsification criteria**: concrete, measurable thresholds stated *before* results
   (e.g. "$\Delta\mathrm{R@1} \ge 0.02$ over baseline on all three splits, 3 seeds"). Also state what result
   would be **inconclusive**.
6. **Assumptions and risks** that could invalidate the interpretation.

Mark open questions as `[NEEDS CLARIFICATION: ...]` (at most 3) and ask the user rather than guessing.

## Next

`/speckit-research-design`.
