---
name: speckit-research-assess
description: 'Assess a research direction: prior art, existing Log evidence, novelty
  and feasibility before committing to a protocol'
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Assess Skill

# Research: Assess

Decide whether a research direction deserves a confirmatory study, before any protocol or compute is committed.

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

1. Restate the direction as one research question. Write `FEATURE_DIR/assessment.md`.
2. **Existing evidence**: search the ProjectHub Research Log (`log_search`, then `log_get` for the best hits) and the
   repository; list what is already known as `log#N` with its evidence status.
3. **Prior art**: find primary sources (papers, official repositories). Cite each with a URL; never invent one. Mark
   anything you could not verify.
4. **Novelty**: what is genuinely unresolved, versus already answered by prior art or our own Log.
5. **Feasibility**: data, compute, time, dependencies, and the smallest experiment that would be informative.
6. **Recommendation**: GO (write a protocol) / EXPLORE FIRST / NO-GO, with the reason.

## Next

GO → `/speckit-research-specify`. EXPLORE FIRST → `/speckit-research-explore`.
