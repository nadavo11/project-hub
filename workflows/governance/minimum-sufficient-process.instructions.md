---
applyTo: "**"
---

# Minimum Sufficient Process — workflow selection for every agent

Canonical source: `project-hub/workflows/governance/minimum-sufficient-process.instructions.md`
ProjectHub points every routed turn at this file. Linking it into `~/.copilot/instructions/`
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

## Routing precedence (decide once, at the top-level task)

1. **Continuation?** A follow-up, approval ("do it", "yes"), status question, hub wake-up, or a request already
   covered by the thread's active spec/protocol resumes that workflow. Never create a second spec for it.
2. **Mandatory review?** Irreversible or destructive operations, data/storage migrations, breaking API or schema
   changes, security boundaries, changes to benchmark/metric methodology, or large compute spending require the
   SOFTWARE or RESEARCH structure (or at least an explicit review step), whatever the user called the task.
3. **Research, Software or Repair?** Choose by the definitions above.
4. **Otherwise DIRECT.**

Classification must be cheap: decide from the request and the context you already have. Do not spawn a
classification or planning agent for an obvious task. Subagents inherit the parent's workflow and receive the
relevant slice of its spec; they never create their own spec.

## Overrides and escalation

- The user (or the ProjectHub workflow selector) may choose Auto, Direct, Repair, Software or Research. Respect it
  unless it conflicts with a mandatory review, compatibility, resource or safety requirement; then escalate and
  say why in one sentence.
- **Correct the routing** when it is wrong. In ProjectHub a cheap rule-based router labels each turn and
  shows it as a badge; it is a hint, not a decision. You read the full context. If the policy calls for a different
  mode (heavier *or* lighter), put one line in your reply, `WORKFLOW-MODE: <direct|repair|software|research> —
  <reason>` (optionally `research exploratory|confirmatory`), and work in that mode. The hub records it for the
  thread. You cannot go below a mandatory review or below a mode the user chose explicitly.
- **Escalate** the same way when the work turns out bigger than its mode: a routine change becomes architectural,
  a bug fix exposes a design problem, an exploratory experiment becomes a campaign, evaluation methodology
  changes, or the active spec no longer covers the work.
- **Never** split consequential work into "trivial" pieces to avoid a required review.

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
