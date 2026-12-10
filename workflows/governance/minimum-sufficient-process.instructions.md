---
applyTo: "**"
---

# Minimum Sufficient Process — workflow selection for every agent

Canonical source: `project-hub/workflows/governance/minimum-sufficient-process.instructions.md`
ProjectHub points agent turns at this file. Linking it into `~/.copilot/instructions/`
(`install.sh --governance`, opt-in) makes it apply to every Copilot session on the account: terminal `copilot`,
VS Code and subagents. Commands per mode: the `hub-workflow` skill.

Use the lightest workflow sufficient to complete the user's request reliably. Process exists to improve
outcomes, not to generate artifacts. **Direct mode is a first-class workflow, not a degraded mode.**
No mode waives correctness, verification, reproducibility where applicable, compatibility, resource limits,
the Research Log protocol or any other existing guideline.

## The four modes

| Mode | Use for | What it requires | Artifacts |
| --- | --- | --- | --- |
| **DIRECT** | Questions, explanations, paper discussions, reading results, status checks, repository inspection, cosmetic or small bounded reversible changes, straightforward fixes with an obvious cause, rerunning an established protocol (another seed, another existing dataset), light plots and diagnostics, routine follow-ups | Execute, verify, report | None |
| **REPAIR** | A nontrivial bug, regression or unexplained behaviour whose cause is not yet known | Reproduce → diagnose (root cause) → repair → verify with a regression check | Optional: `/speckit-bug-assess` report when the investigation is substantial |
| **SOFTWARE** | New subsystems, architectural changes, consequential integrations, persistent schema/API/storage changes, significant cross-component features, changes with real compatibility risk | Vanilla Spec Kit: `/speckit-specify` → (`/speckit-clarify`) → `/speckit-plan` → `/speckit-tasks` → (`/speckit-analyze`) → `/speckit-implement` → `/speckit-converge` | `specs/<feature>/spec.md, plan.md, tasks.md` |
| **RESEARCH** | A new scientific question, hypothesis, method, benchmark or consequential experiment | Research extension (`/speckit-research-*`), **exploratory** or **confirmatory** | `specs/<id>/exploration.md` or `protocol.md` + evidence |

**Exploratory research** (feature inspection, a small pilot, a visualisation, brainstorming mechanisms, failure
analysis, a cheap diagnostic): only an objective, a bounded budget, the configuration and the observations
(`/speckit-research-explore`). **Confirmatory research** (establish superiority, validate a hypothesis,
compare against SOTA, paper-level claims, justify a substantial investment or compute campaign): the full
protocol with prespecified metrics, baselines, controls, success/failure criteria and an independent
methodological review before expensive execution. Exploratory evidence never counts as confirmatory evidence.

**Hybrid research/software** (build X and evaluate whether it helps): one primary RESEARCH protocol; a linked
software spec only for a genuinely substantial implementation component. Never duplicate the specification.

## Selection (Direct first, decided by you, once per task)

1. **Explicit command or preference.** A `/speckit-*` command, a mode chosen in the ProjectHub selector, or a
   stated preference ("just do it", "write a spec first") wins.
2. **Continuation.** A follow-up, approval, status question, hub wake-up or a request covered by the thread's
   active spec/protocol continues that workflow. Never create a second spec for it.
3. **Clear benefit.** Invoke Repair, Software or Research only when that structure would clearly improve the
   outcome (see the table above): new subsystems, persistent schema/API changes, real compatibility risk, a
   hypothesis or a consequential experiment.
4. **Genuine, consequential uncertainty.** If you cannot tell and the choice matters, ask the user one concise
   question, then follow the answer.
5. **Otherwise Direct.** Execute, verify, report.

Decide from the request and the context you already have. Do not run a separate classification step, a router
or a planning agent for this. Subagents inherit the parent's workflow and receive the relevant slice of its spec;
they never create their own spec.

## Escalation and telemetry

- **Escalate** when the work turns out bigger than its mode: a routine change becomes architectural, a bug fix
  exposes a design problem, an exploratory experiment becomes a campaign, evaluation methodology changes, or the
  active spec no longer covers the work. Say so in one plain sentence when it matters to the user.
- **No workflow labels in the user-facing reply.** If you want the hub to record the mode, add an invisible line
  `<!-- workflow: <direct|repair|software|research> [exploratory|confirmatory] -->`. A spec or protocol directory
  you create under `specs/` during the turn is bound to the thread automatically (or name it with
  `<!-- workflow-spec: specs/<dir> -->`).
- **Consequential actions** (deleting user data, force-pushing or rewriting shared history, changing credentials,
  production services or other people's resources) need the user's confirmation when they were not clearly
  requested, whatever the workflow. Ordinary commands, scripts and edits inside the task's scope do not.
- **Never** split consequential work into "trivial" pieces to avoid a review the user asked for.

## Do not

- create specifications, plans, task lists, reports, approval gates or Log entries merely to satisfy a template;
- create placeholder documents for stages you will not use;
- ask for approval of routine steps the user already authorised;
- create a new spec for an ordinary follow-up;
- treat the workflow decision as the Research Log decision. They are independent: a Direct task can yield a
  finding worth a Log node; a full software spec usually yields no Log entry (see the Research Log protocol).

## Concurrency

Several agents may share one repository. Never rely on the shared `.specify/feature.json` pointer: run Spec Kit
scripts with `SPECIFY_FEATURE_NO_PERSIST=1` and your own `SPECIFY_FEATURE_DIRECTORY` (ProjectHub sets both for
bound threads). Do not edit another thread's spec or protocol directory. New feature directories use timestamp
prefixes, so parallel agents cannot collide on a number.
