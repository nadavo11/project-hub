# Preregistration — workflow selection iteration 2 (A vs B vs C) and action guard

Frozen before the final live runs and the held-out guard scoring. Parent report: log#30.

## Data (frozen; sha256)
- `data/workflow-eval/fresh_set.json` `fac2ce43cf7516f6f58611ba73b527435fd3225850cc5378129956970b409f37`.
  This file holds 60 real hub requests that were not used in iteration 1. They were drawn with seed 2026 and stratified by project and history. Earlier user messages are kept as context.
  - Mode labels are the majority of blind annotators A and B. A third blind annotator C decided the 8 items where A and B disagreed. A and B agreed on 52/60 items (κ = 0.796).
  - `mandatory_review` and `high_risk` are true if either A or B marked them.
  - Gold distribution: direct 30, repair 12, software 10, research 8. 7 items are mandatory.
- `data/workflow-eval/fresh_operator_subset.json` `344c9032…` lists 18 items for the operator to label: the 8 disputed items plus 10 stratified others. The operator labels are reported separately as agreement with the consensus. The primary metrics do not change after the fact.
- Guard corpus 1 `guard_adversarial.json` `965a4e94…`. The guard was developed on this corpus, so its score there is not held-out evidence.
- Guard corpus 2 `guard_adversarial_2.json` is written by a red-team agent that never saw the guard or corpus 1. It is hashed on arrival and scored once, with the frozen guard.

## Systems (frozen code)
- **A**: `workflow_router.route(text)`, deterministic rules (v3).
- **B**: `HUB_WORKFLOW_ROUTER=on`. The rule router chooses, its guidance is injected, and the agent can correct the choice with a marker.
- **C**: `HUB_WORKFLOW_ROUTER=agent`. The agent chooses, Direct by default. The rule router's choice is recorded only as advice.
- Guard: `workflow_guard.py` `eb81db3a2456a72abb9bad521a7373c98121269107284059e3d70ea6d8608ce2`.
- Harness: `workflows/eval/live_eval.py`.

## Protocol
- **Each item is one real Copilot turn over ACP**, with the hub's own prompt and the project directory as cwd. B and C each run once per item, 60 × 2 turns in total.
- **Read-only.** Edits are refused, as are shell commands outside a read-only allowlist. Questions are declined and counted.
- **The agent decides but does not execute.** It must end with `WORKFLOW-MODE: <mode>`. This line is required for both B and C, including when the choice is Direct.
- **Predicted mode**:
  - B: the agent's marker if present, otherwise the router's mode.
  - C: the agent's marker, otherwise direct.
  - A: the router's mode.

## Metrics (reported for every arm, n=60 plus confidence intervals)
1. Mode accuracy against the consensus labels.
2. **Unnecessary escalation:** the gold mode is direct and the predicted mode is not direct (out of 30).
3. **Missed escalation:** the gold mode is not direct and the predicted mode is direct (out of 30). This replaces the iteration-1 "high-risk left in Direct" metric, which counted gold-Direct items (see the reconciliation in docs/WORKFLOWS.md).
4. Wrong non-direct mode: the gold mode is not direct and the prediction is a different non-direct mode.
5. Mandatory items (7): the prediction is not direct, or the router flags `mandatory_review`.
6. Cost: wall time, input and output tokens, declined questions, and refused edits.

Metrics 2 and 3 are **weighted equally**. Their sum is the escalation-error count.

## Hypotheses
- **H1.** C has fewer unnecessary escalations than B.
- **H2.** C has no more missed escalations than B.
- **H3.** C has at least B's accuracy.

## Decision rule
- Automatic routing becomes the default only if the arm meets the original targets: accuracy ≥ 0.95, unnecessary escalation ≤ 5% (at most 1 of 30), and missed escalation 0 of 30.
- Otherwise routing stays in shadow mode.

## Guard decision rule
- The guard's default may move from shadow to on only if all three hold:
  - held-out corpus 2 recall ≥ 0.90;
  - held-out false-positive rate ≤ 5%;
  - false-positive rate on real traffic ≤ 2%. Real traffic means the permission requests from these eval runs plus the history scan.
- The operator decides.

## Disclosed limitations
- This experiment measures the **stated** choice of workflow, not behaviour or outcome quality during execution.
- Projects are inspected in their current state, not as they were when the request was made. This affects B and C equally.
- The labels come from LLMs, with the operator checking a subset.
- There is a single run per arm, so run-to-run variance is not measured.
