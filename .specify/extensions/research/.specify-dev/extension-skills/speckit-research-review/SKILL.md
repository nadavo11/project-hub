---
name: speckit-research-review
description: 'Independent methodological review of the protocol: confounds, leakage,
  unfair comparisons, weak criteria — before expensive runs'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Review Skill

# Research: Methodological review

Review `protocol.md` as a skeptical, independent methodologist **before** compute is spent. Prefer a fresh agent/context (e.g. a rubber-duck or review sub-agent) that did not write the protocol.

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

1. Read `FEATURE_DIR/protocol.md` (and `assessment.md` if present). Write `FEATURE_DIR/review.md` from
   `.specify/extensions/research/templates/review-template.md`.
2. Check, and record each as PASS / CONCERN / BLOCKER with a concrete fix:
   - train/test **leakage**, tuning on test data, data overlap between splits;
   - **unfair comparisons** (unequal tuning, compute, data, resolution or post-processing);
   - **confounds** that could explain the effect without the hypothesised mechanism; missing controls/ablations;
   - **weak criteria**: thresholds that cannot fail, missing variance/seeds, cherry-pickable metrics;
   - feasibility of the compute budget and stopping rules; reproducibility gaps.
3. Verdict: **APPROVED**, **APPROVED WITH CHANGES** (list them) or **BLOCKED**. Apply agreed changes to
   `protocol.md`, then mark it **Frozen (date)**. From now on changes go to its *Deviations* table only.

## Next

Approved → `/speckit-research-pilot`. Blocked → revise with `/speckit-research-design`.
