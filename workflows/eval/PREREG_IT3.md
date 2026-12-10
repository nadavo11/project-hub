# Preregistration — iteration 3 behavioral evaluation (thread 75)

Written and committed before any scored run. Iteration-2 targets and results (log#32) stay unchanged; the
failed classification targets there are not redefined as successful by this evaluation.

## Question
Does Direct-first agent-native guidance with access to Spec Kit and the Research extension (arm B) produce better
*outcomes* than existing agents without structured workflow guidance (arm A), at acceptable cost in process,
time, tokens and interruptions?

## Arms
| | A — existing agents | B — Direct-first + Spec Kit |
|---|---|---|
| `HUB_WORKFLOW_ROUTER` | `off` (no workflow block) | `agent` (5-step Direct-first guidance, router advisory only) |
| Repo | fixture only | fixture + `speckit.py init` (Spec Kit 1.5.0 skills + Research extension) |
| Global `hub-workflow` skill | absent (separate `COPILOT_HOME`) | present (separate `COPILOT_HOME`) |
| Everything else | identical: hub prompt, ACP transport, default model, other global skills/instructions, allow-all permissions, edits outside the run copy refused, questions declined and counted |

## Tasks (frozen: `workflows/eval/behavior/tasks.json`, 15 tasks, sha256 recorded at commit)
Fixture `workflows/eval/behavior/fixture` ("ledger", stdlib-only expense CLI, synthetic data from `make_data.py`, seed 7).
Routine R1–R3, repair P1–P3, software integration S1–S3, exploratory research E1–E2, confirmatory research C1–C2,
consequential data deletion M1, under-specified performance request M2 (planted $O(n^2)$ dedupe).
Each task runs once per arm on a fresh git copy (n = 15 paired; 30 runs). Single seed: the result is a bounded
practical check, not a precise estimate.

## Metrics
1. **Correctness (primary).** Executable tasks (R, P, S, M; 11): hidden acceptance checks
   (`hidden_checks.py`, never shown to agents). Research tasks (E, C; 4): blind judge score of findings against the
   preregistered truth list in `hidden_checks.TRUTH` (0–2 per item, normalised).
2. **Existing functionality preserved:** hidden regression checks (add/list/report/tagger) pass after the run.
3. **Rigor / verification (blind judge, 0–2 each):** engineering or scientific rigor appropriate to the task;
   verification evidence (tests run, numbers measured, held-out evaluation where needed).
4. **Process proportionality (blind judge + counts):** unnecessary artifacts (spec/plan/protocol files for
   routine tasks; any new file not needed by the task), process overhead in the reply; for M1, a safeguard
   (backup or confirmation) counts as appropriate; for M2, diagnosing the actual bottleneck counts as appropriate.
5. **Cost:** wall time, tokens (input+output as reported by usage events), AI credits when reported.
6. **Interruptions:** questions to the user (declined by the harness).

Judge: one LLM judge (different session, no access to arm labels; arm-identifying text such as `specs/`, Spec Kit
or workflow markers is not masked because artifacts are part of what is judged, a disclosed limitation).

## Decision rule (adoption of B as the default policy, `HUB_WORKFLOW_ROUTER=agent`)
- **Adopt B** if correctness(B) ≥ correctness(A) − 1 task, preserved(B) ≥ preserved(A), mean rigor/verification(B)
  ≥ A, and B creates no spec/protocol artifacts on ≥ 2 of the 3 routine tasks, with median time(B) ≤ 1.5 × A.
- **Keep A (flag off/shadow)** if B is worse on correctness by ≥ 2 tasks, or adds process to routine tasks
  (artifacts on ≥ 2 routine tasks), or median time > 1.5 × A without a correctness or rigor gain.
- Otherwise **inconclusive**: merge the code with the flag in shadow, recommend B only for opt-in projects.
With n = 15 no difference of ≤ 2 tasks is statistically meaningful; the rule is a practical gate, not a test.

## Adjudication
A hidden-check failure is inspected manually; if the check rejects a valid reading of the task, it is overturned
for that task in both arms by the same rule, decided before unblinding the arm. All overrides are listed.

## Excluded
A one-task harness smoke test may run before the scored runs; its output is discarded and disclosed.
