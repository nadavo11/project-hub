---
name: speckit-research-run
description: Execute the reviewed protocol reproducibly, recording configurations,
  seeds, artifacts and every deviation
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: project-hub
  source: extension:research
  version: 0.1.0
---

# Research Run Skill

# Research: Run

Execute the frozen protocol's run matrix reproducibly.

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

1. Confirm `protocol.md` is frozen and `review.md` approved it. If not, stop and say so.
2. Execute the run matrix. Respect the compute budget and early-termination rules. Long jobs run in the background
   (ProjectHub: `hubctl.py run --stall ... -- <cmd>` and end the turn with a registered wake-up; never sleep or poll).
3. Record each run in `FEATURE_DIR/results.md` (*Runs* table: id, config, seed, commit, command, status, artifact path).
   Failed or crashed runs are recorded, not dropped.
4. Any departure from the protocol goes into the *Deviations* table of `protocol.md` with the reason and whether it
   was made before or after seeing results.

## Next

`/speckit-research-evaluate`.
