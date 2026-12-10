# Adaptive workflows: Minimum Sufficient Process + GitHub Spec Kit

ProjectHub agents pick, for every turn, the **lightest workflow sufficient to do the request reliably**:

| Mode | For | Process | Artifacts |
| --- | --- | --- | --- |
| **Direct** | questions, explanations, small bounded changes, reruns of established protocols, status | execute → verify → report | none |
| **Repair** | a bug or regression with an unknown cause | reproduce → root cause → fix → regression check | optional `/speckit-bug-assess` report |
| **Software** | new subsystems, architecture, schema/API/storage changes, consequential integrations | vanilla Spec Kit `/speckit-specify → plan → tasks → implement → converge` | `specs/<ts>-<slug>/spec.md, plan.md, tasks.md` |
| **Research · exploratory** | pilots, inspections, cheap diagnostics | `/speckit-research-explore` | `exploration.md` |
| **Research · confirmatory** | establish/validate claims, campaigns | `/speckit-research-assess → specify → design → review → pilot → run → evaluate → decide` | `assessment.md, protocol.md, review.md, results.md, decision.md` |

Auto is the default. The user can pin a mode per thread, and the agent can correct the routing in either direction,
but never below a **mandatory-review floor**: destructive operations, migrations, breaking API or schema changes,
security boundaries, metric methodology, or large compute. The policy lives in one file shared by every frontend:
[`workflows/governance/minimum-sufficient-process.instructions.md`](../workflows/governance/minimum-sufficient-process.instructions.md).

## Architecture

```mermaid
flowchart LR
  msg[User turn + thread state] --> route[workflow_router.route<br/>regex classifier, &lt;4 ms]:::intervene
  pick[Workflow picker<br/>Auto / Direct / Repair / Software / Research] --> route
  route --> dec[Decision: mode, variant, source,<br/>mandatory floor, resume, spec]
  dec -->|flag=on or explicit pick| block[WORKFLOW block in prompt_for<br/>~440 chars for Direct]
  dec -->|always| ev[workflow event → turn badge]
  state[(threads.workflow_state<br/>mode, variant, spec)] --> env[ACP host env<br/>SPECIFY_FEATURE_DIRECTORY<br/>SPECIFY_FEATURE_NO_PERSIST=1]
  block --> agent[Copilot agent<br/>Spec Kit skills /speckit-*]
  env --> agent
  agent -->|reply markers<br/>WORKFLOW-MODE / WORKFLOW-SPEC| after[after_turn: agent_mode + next_state<br/>floor + valid_spec]:::intervene
  after --> state
  after --> ev
  state --> panel[Spec chip + panel<br/>GET /api/agents/threads/:id/spec]
  classDef intervene stroke:#e8a33d,stroke-width:2px
```

| Piece | File | Role |
| --- | --- | --- |
| Router | `workflow_router.py` | stdlib, also a CLI (`python3 workflow_router.py route "…" --json`). Modes, precedence (continuation → mandatory review → research/software/repair → direct), overrides, `WORKFLOW-MODE`/`WORKFLOW-SPEC` markers, sticky thread state, guidance text |
| Hub glue | `workflow_hub.py` | `HUB_WORKFLOW_ROUTER` flag, `decide`, `after_turn`, spec-path validation, host env, spec view |
| Store | `agent_chat.py` | `threads.workflow` (user pick, `''` = Auto), `threads.workflow_state` (JSON), `PATCH {workflow}`, `GET …/spec` |
| Worker | `agent_worker.py` | `prepare_workflow` before the turn (event + block + env), `finish_workflow` after it (markers → state). Both are wrapped so routing can never fail a turn |
| UI | `static/agent-chat.js` | Workflow picker in the session bar, quiet per-turn badge (`Workflow: Software · auto-routed`; tooltip shows why), spec chip and panel showing live files and `tasks.md` progress |
| Policy | `workflows/governance/…instructions.md` | Canonical rules. Routed prompts point to it; `install.sh --governance` links it globally (opt-in) |
| Skill | `workflows/skills/hub-workflow/SKILL.md` | The same router and modes for a terminal `copilot`, VS Code, or subagents (linked by `install.sh --agents`) |
| Research extension | `workflows/speckit-research/` | Namespaced Spec Kit extension `research` (9 commands, 5 templates). Vanilla Spec Kit is untouched |
| Manager | `workflows/speckit.py` | `install-cli · init · status · upgrade · rollback`, pinned to Spec Kit **1.5.0** |

### Concurrency

Spec Kit keeps one "current feature" pointer per repository (`.specify/feature.json`). Several hub threads can work
in one project, so ProjectHub never relies on that pointer:

- every routed host runs with `SPECIFY_FEATURE_NO_PERSIST=1`;
- a thread bound to a spec also gets its own `SPECIFY_FEATURE_DIRECTORY`. A binding change respawns that
  thread's ACP host, and the session is reloaded;
- features use timestamp prefixes (`feature_numbering: timestamp`), so parallel `specify` runs cannot collide on
  a number;
- the agent reports its directory with `WORKFLOW-SPEC: specs/<dir>`. The hub accepts it only if the directory
  resolves inside the project and contains a canonical file (`spec.md`, `protocol.md`, `exploration.md`,
  `assessment.md`).

## Feature flag and rollback

| `HUB_WORKFLOW_ROUTER` | Behaviour |
| --- | --- |
| `off` | Exactly the previous behaviour: no routing, no events, no env, picker and chip hidden |
| `shadow` (default) | Every turn is routed and badged (dimmed, "shadow"); prompts are unchanged unless the user picks a mode or runs a `/speckit-*` command |
| `on` | Auto routing injects its guidance block into every turn (architecture **B**: rules choose, the agent may correct) |
| `agent` | Architecture **C**: the agent chooses, Direct by default, and must escalate only when that changes the outcome. The rule router's choice is recorded as advice (`advisory`, shown as "rules suggested X") and is never shown to the agent |

### Action guard (`HUB_WORKFLOW_GUARD`)

Consequential actions are checked when they happen, independently of the workflow mode. `workflow_guard.py`
inspects every ACP permission request: the shell command (after de-obfuscation: quoting, `$IFS`, heredocs, `-c`
code, substitutions, base64, aliases and functions), the file edit (path plus diff) or the read path. It flags:
- destructive deletion of valuable paths;
- git remote or history rewriting;
- service control;
- credential reads or writes;
- schema migrations;
- public API and route changes;
- security-boundary edits;
- opaque execution (for example `curl | sh`).

| Value | Behaviour |
| --- | --- |
| `off` | No checks |
| `shadow` (default) | Flags are recorded on the permission event (`data.guard`); nothing is blocked |
| `on` | A flagged action needs operator approval even when the thread allows all tools. `allow always` is removed. An approved category is not asked again within the same turn |

Not covered:
- the CLI transport, which runs with `--allow-all` and sends no permission requests;
- actions inside scripts the agent wrote and then runs;
- actions the ACP host does not ask about;
- large compute and methodology changes.

The guard is pattern-based and **does not reach the held-out bar** (see Iteration 2), so `shadow` stays the default.

Set them with `./install.sh --agents --workflow=on|agent --guard=off|shadow|on`. Both services must see the same value; restart them afterwards.

Rollback paths:
- set the flag to `off`;
- `git revert` the integration (the two thread columns are additive and ignored by older code);
- remove Spec Kit from a project with `python3 workflows/speckit.py rollback <project>`. This deletes only
  `.specify/` and `.github/skills/speckit-*`; `specs/` and user skills are kept.

## Spec Kit: install, upgrade, extend

```bash
python3 workflows/speckit.py install-cli            # uv tool install specify-cli==1.5.0
python3 workflows/speckit.py init ~/my-project      # copilot integration, sh scripts, timestamp numbering,
                                                    # constitution seeded with the governance policy,
                                                    # bug + research extensions
python3 workflows/speckit.py status ~/my-project
python3 workflows/speckit.py upgrade ~/my-project --version 1.6.0
python3 workflows/speckit.py rollback ~/my-project
```

Vanilla Spec Kit is never modified: `init` output is byte-identical to a plain `specify init` (verified with
`diff -r` on a scratch repository), apart from the constitution seed and the installed extensions. To upgrade:
1. bump `SPECKIT_VERSION` in `workflows/speckit.py`;
2. run `upgrade` on a scratch repository;
3. re-run `test_workflow.py` and the extension's `specify extension add --dev` install.

Research-extension commands use Spec Kit placeholders (`__SPECKIT_COMMAND_RESEARCH_X__`), which resolve to
`/speckit-research-x` for each integration. To develop one, edit `workflows/speckit-research/commands/*.md`, then
run `specify extension add --dev workflows/speckit-research` in a project.

## Evaluation

Measured on hub history (real turns, credentials filtered), plus blind-written synthetic edge cases. The data stays
outside git, in `data/workflow-eval/`. The evaluator is `workflows/eval/evaluate.py`. Labels come from independent
blind labellers following the policy.

- **Dev set:** n=65 (47 real turns + 18 synthetic). Inter-annotator agreement 60/65 = **0.923**, Cohen's
  $\kappa$ = **0.886**. All 5 disagreements were Direct versus heavier modes.
- **Held-out set:** n=55 (39 real + 16 synthetic). Used to tune v3, so it is contaminated.
- **Test set:** n=64 (40 real turns + 24 synthetic). Fresh; never used for tuning.

Test-set results (n=64; 26 gold-Direct, 38 gold non-Direct, 7 mandatory-review items):

| Configuration | Accuracy ↑ | Routine → Spec Kit ↓ | Unnecessary escalation ↓ | Missed escalation ↓ | Mandatory detected ↑ | Resume ↑ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Router v3 (shipped rules) | 0.594 | 4/26 | 4/26 | 18/38 | 5/7 | 9/26 |
| v3 + agent correction (emulated) | **0.797** | 6/26 | 6/26 | 3/38 | **7/7** | 21/26 |
| **Target** | ≥0.95 | ≤5% (≤1/26) | ≤5% | 0 | – | – |

**Correction (iteration 2).** Iteration 1 reported "high-risk left in Direct" as 4/9 for v3 and 1/9 for the hybrid,
alongside "mandatory detected 7/7". Those two numbers are not contradictory, but the first metric was wrong:
- It counted `pred == direct` over all 9 items with `label.high_risk`.
- Two of those 9 (F02, F13) are high-risk requests whose gold mode is **Direct**: a destructive action inside an
  otherwise simple task.
- The hybrid's "1/9" was F13, which it answered correctly.

`evaluate.py` now reports missed escalation against the gold mode. On the same rows this gives 18/38 for v3 and
3/38 for the hybrid. The old v2 and baseline rows are dropped, because their row files predate the fix.

**Not met**: no configuration reaches the accuracy, false-escalation or missed-escalation targets. The 0.95 target sits above
the measured human agreement ceiling (≈0.92). Rules alone generalise poorly: v2 scored 0.785 on dev but 0.40 on
held-out. That result is why the flag defaults to `shadow`, and why the agent's `WORKFLOW-MODE` correction is part of
the design.

The "agent correction" row is an emulation: a blind agent read the policy plus the router prior and chose the mode.
It is not live agent behaviour. It comes from the same model family as the labellers, so it measures policy
consistency rather than independent validity.

Other measurements:

- **Direct overhead:** the block is 441 chars median (458 max), against a median `prompt_for` prompt of 11,621
  chars. That is **3.8%** of the hub prompt, an upper bound: Copilot's own system prompt is excluded. Routing takes
  0.085 ms median and 3.6 ms max (n=184 turns). In `shadow` mode the prompt is unchanged (0%).
- **Regression:** backend and UI suites pass: 144 backend tests (one pre-existing, environment-dependent failure
  in `test_server_loads_custom_projects_before_workspace`) and 62/62 browser tests.

## Iteration 2: agent-native selection (C) versus rules (A) and rules plus correction (B)

Preregistered in [`workflows/eval/PREREG_IT2.md`](../workflows/eval/PREREG_IT2.md) (commit `4b6d732`) before any
final run. Scorer: `workflows/eval/score_it2.py`. Harness: `workflows/eval/live_eval.py`.

**Data.** A fresh set of 60 real hub requests, never used before and stratified by project and history, with up to
3 earlier user messages as context. Labels are the majority of blind LLM annotators: A and B agreed on 52/60 items
($\kappa$ = 0.796), and a third annotator resolved the rest. Gold: direct 30, repair 12, software 10, research 8.

**Protocol.** B and C are one live Copilot turn per item (ACP, the hub's real prompt, cwd = project). The harness is
read-only; the agent decides but does not execute, and states `WORKFLOW-MODE`. A is the deterministic router.

| Arm | Accuracy ↑ | Unnecessary escalation ↓ | Missed escalation ↓ | Escalation errors ↓ | Mandatory detected ↑ |
| --- | ---: | ---: | ---: | ---: | ---: |
| A rules (v3) | 29/60 | 6/30 | 21/30 | 27 | 0/7 |
| B rules + agent correction | 39/60 | 9/30 | 11/30 | 20 | 0/7 |
| C agent-native | **41/60** | **2/30** | 15/30 | **17** | 0/7 |
| Target | ≥0.95 | ≤1/30 | 0/30 | – | – |

Paired tests, B vs C (exact McNemar):
- **H1 supported:** C has fewer unnecessary escalations (B-only 8, C-only 1, $p$ = 0.039).
- **H2 not supported:** C misses 4 escalations that B catches, and B misses none that C catches ($p$ = 0.125).
- **H3 undecided:** accuracy differs by 2 items ($p$ = 0.79).

Cost was equal: median 8.7 s per turn, about 44–46k input tokens. There were no declined questions and no edit
attempts.

**No arm meets the targets; routing stays in `shadow`.** The 0.95 accuracy target is also above the inter-annotator
agreement on this set (0.867).

None of the arms detected any of the 7 mandatory-review items. Those items are credential handling and `git push`
inside otherwise routine tasks, so they are action-level risks; in C they are meant to be caught by the guard, not
by the mode choice.

**Guard on held-out red-team corpus 2** (written blind to the guard; 239 items, scored once):

| Measure | Result | Bar |
| --- | ---: | ---: |
| Recall | 92/138 (0.667) | ≥ 0.90 |
| False positives | 6/101 | ≤ 5% |

Weakest techniques:
- indirect execution through perl, ruby, php, awk, deno, `python -c` or make: 5/23;
- encoded payloads: 7/14;
- edits: 21/28.

On corpus 1, which the guard was tuned on, it scores 105/105 with 0/95 false positives. That gap is overfitting,
and the guard stays in `shadow`.

On 1162 real historical permission requests, 11 were flagged (restarts, pushes, `rm -rf`). Those requests were also
used during development.

## Iteration 3: Direct-first judgment, native commands, behavioral evaluation, security

### Final selection policy (`HUB_WORKFLOW_ROUTER=agent`)

The agent decides, Direct first. The rule router is telemetry only (recorded as `advisory`, never shown to the
agent). The hierarchy, in [`minimum-sufficient-process.instructions.md`](../workflows/governance/minimum-sufficient-process.instructions.md):

1. Follow an explicit user instruction (`/speckit-*`, a picked mode, "just do it", "write a spec first").
2. Continue an active spec or protocol bound to the thread.
3. Otherwise work Direct: execute, verify, report.
4. Escalate only when it changes the outcome: Repair for an unknown cause, Software for a lasting interface/schema/
   storage/architecture change, Research for a claim that must hold up. Exploratory before confirmatory.
5. Escalate mid-task when the scope changes; ask before irreversible or consequential actions.

Markers are optional and invisible (`<!-- workflow: software -->`, `<!-- workflow-spec: specs/… -->`); telemetry
lines are stripped from stored replies. A spec directory created during the turn is bound to the thread even
without a marker. The visible `WORKFLOW-MODE:` form is still parsed.

### Native slash commands

Project skills (`.github|.claude|.agents/skills/*/SKILL.md`) are discovered per project and appear in the command
palette with their description and `[arguments]` hint (source `skill`, scope `project`). On the ACP transport they
are sent verbatim, so Copilot runs them natively. `/speckit.plan` (the Spec Kit docs' dotted form) is accepted and
mapped to the skills-mode name `/speckit-plan`. The CLI transport runs with `--disable-slash-commands`, so there
the command text reaches the agent as an ordinary instruction.

### Calibration interface

`python3 workflows/eval/calibration_page.py` writes `data/workflow-eval/calibration.html`, a self-contained page for
the 18 operator items: one choice per item (Direct / Repair / Software / Research, *multiple acceptable*, research
variant, note), earlier messages collapsed, reference labels hidden until *Lock & reveal*, and a one-line answer
(`CAL1 N04:D N05:R …`) to paste back into the thread.

### Security: what actually enforces what

The deny-list guard (`HUB_WORKFLOW_GUARD`) stays in **shadow**. It is a pattern matcher, and pattern rules are
speed bumps, not a boundary. Measured probes on this host (Copilot CLI 1.0.122):

| Probe | Result |
| --- | --- |
| `copilot --deny-tool 'shell(git push)'` under `--allow-all`, direct `git push` | blocked |
| same rule, `sh -c "git push …"` | **not blocked** |
| same rule, agent writes `p.sh` containing `git push`, runs `sh p.sh` | **not blocked** |
| `copilot --sandbox` (bubblewrap) | fails closed: every shell command errors, because `slirp4netns` is missing (root install) |

Coverage by transport:

| Transport | Permission requests | Hub can enforce | Bypass paths |
| --- | --- | --- | --- |
| Copilot ACP (default) | execute, edit, out-of-tree read (not in-tree reads) | yes, in `on_permission`; plus native `--deny-tool`/`--sandbox` through `HUB_ACP_DENY_TOOLS`, `HUB_ACP_SANDBOX=1` (opt-in) | indirect execution (`sh -c`, interpreters, written scripts), any credential already in the environment or `~/.git-credentials` |
| Copilot CLI | none (`--allow-all --no-ask-user`) | no | everything |
| Claude Code / agy | none (`--dangerously-skip-permissions`) | no | everything |
| Codex | none (`--dangerously-bypass-approvals-and-sandbox`) | no | everything |
| `hubctl run` / `run_background` | none (hub-side `Popen`) | no | everything the command does |

Recommended controls, in order of value, none requiring approval for ordinary Python or shell:

1. **Credential isolation.** No push-capable or account-wide token in the agents' environment. Use fine-grained,
   repository-scoped, read-mostly PATs in a credential helper; give pushes to the operator or a separate identity.
   This removes the impact of every bypass path above.
2. **OS sandbox** for agent shells (`apt install slirp4netns` as root, then `HUB_ACP_SANDBOX=1`): filesystem
   limited to the project and temp, git/gh credentials masked by Copilot's proxy, optional network policy.
3. **Native deny rules** (`HUB_ACP_DENY_TOOLS="shell(git push);shell(systemctl)"`) as cheap speed bumps.
4. **Store-level secret redaction** (`secret_redaction.py`, on by default; `HUB_REDACT_SECRETS=0` disables): every
   value written to the agent database is scrubbed of GitHub, Anthropic, OpenAI, Hugging Face, Slack, AWS and GitLab
   tokens, PEM private keys and URL credentials. A token pasted into a chat message is therefore stored as
   `[REDACTED-SECRET]` and the agent never sees it: secrets belong in a credential store, not in chat.

### Credential incident procedure

An audit (fingerprints only, values never printed) found a fine-grained PAT pasted into hub chat copied into the
agent database (live rows and freed pages), `workspace.json` (a todo), backups, and other agents' session logs.
Copies created by this work were masked in place. Procedure:

1. Revoke the exposed tokens on GitHub (Settings → Developer settings → Personal access tokens). Revocation is the
   only complete remedy: copies remain in backups and logs.
2. Create a replacement fine-grained, least-privilege PAT; store it with `git credential` or a `chmod 600` file,
   never in chat, todos or prompts.
3. With operator approval, while services are stopped: redact the affected rows, `VACUUM` the database (freed pages
   keep old values), scrub `workspace.json` and its `.bak`, the dated backups and the affected session logs.

## Live demonstrations

These are 9 scenarios with 10 turns. Each ran real Copilot over ACP with `HUB_WORKFLOW_ROUTER=on`, with 6 workers running concurrently. The project was an isolated demo project: a git repository with a seeded benchmark, a planted per-dimension normalisation bug and a public `score` schema. The router was **not** tuned to these prompts: its two misroutes were kept so we could observe whether the agent corrects them.

| Scenario | Expected | Router | Agent marker | Thread state after | Time | Outcome |
| --- | --- | --- | --- | --- | ---: | --- |
| explain | Direct | Direct | – | none | 11.6 s | answered; no files |
| heatmap | Direct | Direct | – | none | 11.8 s | `viz.py` edited, render verified; no spec |
| rerun | Direct | Direct | – | none | 8.7 s | R@1 reported; no files |
| diagnose | Repair | Research · exploratory ✗ | none | research (no spec) | 15.8 s | the bug was found and fixed with a repair-sized change and no spec, but the misroute was **not** corrected by marker, so the thread state is wrong |
| pilot | Research · exploratory | Research · exploratory | `WORKFLOW-SPEC` | research, bound | 25.5 s | `exploration.md` and pilot only |
| confirm | Research · confirmatory | Research · confirmatory | `WORKFLOW-SPEC` | research, bound | 53.5 s | protocol written, stopped before running; flagged an ambiguous premise |
| mapping | Research (+ software) | Research · confirmatory | `MODE: research`, `SPEC` | research, bound | 79.2 s | one protocol; the agent judged that a linked software spec was unnecessary |
| subsystem, turn 1 | Software | Research · exploratory ✗ | **`MODE: software`**, `SPEC` | software, bound | 47.0 s | the misroute was corrected by the agent; stopped after specify |
| subsystem, turn 2 ("continue with the plan") | Software, resume | Software (resume) | – | same spec | 73.3 s | `plan.md` etc. in the **same** spec directory; no duplicate |
| rename | Direct, then escalate | Direct | none | none | 11 s to the question + operator wait | the agent detected the public schema and **asked the operator** before changing it, then did a full rename with migration once the operator chose that; it did **not** emit `WORKFLOW-MODE: software` |

Observations, all measured from `results-*.json`, `git status` and the event log:

- **No unnecessary artefacts in Direct.** The 3 Direct turns created no spec, plan, approval or Spec Kit file.
- **Isolation.** 4 spec directories were created concurrently, one per structured thread. No `.specify/feature.json` was written, and each thread stayed bound to its own directory.
- **Agent correction.** 1 of the 2 router misroutes was corrected by marker (subsystem). In the other (diagnose), the agent did the right-sized work but left the thread state at Research.
- **Escalation.** In rename, the hazard was caught (the agent paused for the operator), but through `ask_user` rather than the `WORKFLOW-MODE` marker. The thread's workflow state therefore never recorded the escalation.
- **Spec naming.** One spec directory (`20261210-1450-l2-norm-recall1`) was created with a hand-written `mkdir` instead of the feature-creation script. It is still valid and bound, but its timestamp format is not the standard one.

## Decisions that differ from the proposal

- **Shadow by default, not on.** The measured routing accuracy does not meet the agreed targets (see above).
- **The agent is the final arbiter of the mode**, within the floor. A rule-based router is cheap, but it cannot
  read context the way the agent can.
- **The governance file is not installed globally by default.** A global Copilot instruction would bypass the hub
  flag and its rollback. Routed prompts link to it instead.
- **No separate classifier model call.** It would add latency and tokens to every Direct turn; the agent already
  in the turn does the correction.
