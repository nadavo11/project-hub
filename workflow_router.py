#!/usr/bin/env python3
"""Adaptive workflow router: pick the minimum sufficient process for one top-level task.

Policy: workflows/governance/minimum-sufficient-process.instructions.md (the canonical text).
This module is the deterministic, testable part of that policy. It is stdlib-only and is used by the
ProjectHub coordinator (agent_worker.py) and from a terminal:

    python3 workflow_router.py route "Add a notebooks subsystem" [--mode auto] [--previous software] [--json]

Precedence: continuation → mandatory review → research / software / repair → direct.
Since iteration 3 the default hub policy is Direct-first agent judgment (HUB_WORKFLOW_ROUTER=agent): this rule
router only records an advisory label (telemetry). Agents may record their mode with an optional invisible
`<!-- workflow: <mode> -->` line (the visible `WORKFLOW-MODE:` form is still parsed).
"""
import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

MODES = ("direct", "repair", "software", "research")
CHOICES = ("auto",) + MODES
VARIANTS = ("exploratory", "confirmatory")
RANK = {"direct": 0, "repair": 1, "software": 2, "research": 2}
LABELS = {"direct": "Direct", "repair": "Repair", "software": "Software", "research": "Research"}
ROOT = Path(__file__).resolve().parent

_I = re.I | re.M


def _rx(*parts):
    return re.compile("|".join(parts), _I)


# ---- continuation -----------------------------------------------------------------------------------
WAKEUP = re.compile(r"^\s*\[Hub wake-up\]")
FOLLOWUP = _rx(
    r"^\W*(yes|yep|yeah|ok(ay)?|sure|fine|great|nice|good|cool|perfect|thanks?|go|go on|go ahead|do it|do that|"
    r"continue|proceed|carry on|keep going|next|status|progress|done\??|and\??|so\??|well\??)\b[\s\W]*$",
    r"^\W*\?+\W*$",
    r"^\W*(what are you doing|where are we|how is it going|any (news|progress)|what'?s the status)\b",
    r"^\W*(yes|ok(ay)?|good|nice|cool|great|go|do)\b.{0,60}$",
    r"^\W*(do|implement|go with|start with|continue with|proceed with)\s+(part|option|step|phase|stage|item)?\s*"
    r"([a-z0-9]{1,2}|it|that|this|them|all|both|the (rest|plan|next (one|step)))\b.{0,40}$",
    r"^\W*(continue|resume|carry on|keep going|proceed)\b",
)
STILL_BROKEN = _rx(r"\b(you did(n'?t| not) fix|still (not|broken|doesn'?t|does not|fails?|the same|wrong|there|missing)|"
                   r"not fixed|same (problem|issue|error|bug)|again (broken|wrong|missing)|didn'?t work|did not work)\b",
                   r"^\W*(fix|solve|repair) (it|this|that)\b")

# ---- mandatory review -------------------------------------------------------------------------------
DESTRUCTIVE = _rx(
    r"\b(drop|truncate|wipe|purge|nuke|delete|remove|erase)\b[^.\n]{0,40}\b(table|tables|database|db|schema|"
    r"all( \w+){0,2} (data|runs|results|projects|threads|entries|files|checkpoints|logs)|history|backups?|branch(es)?|"
    r"bucket|dataset)\b",
    r"\b(rm -rf|force[- ]push|push --force|-f push|reset --hard|filter-branch|filter-repo|bfg)\b",
    r"\brewrite\b[^.\n]{0,20}\bhistory\b",
)
MIGRATION = _rx(r"\bmigrat(e|es|ed|ing|ion)\b", r"\b(schema|storage (format|layer|backend))\s+(change|migration)\b",
                r"\b(chang(e|es|ing)|alter(s|ing)?|modif(y|ies|ying)|renam(e|es|ing))\b[^.\n]{0,40}\b(persisted|persistent|"
                r"stored|database|db|sqlite)\b[^.\n]{0,30}\b(schema|table|columns?|format)\b",
                r"\b(public|external|published) (api|endpoint|contract|interface)\b",
                r"\bbreaking (api|change|schema)\b", r"\b(move|switch|port)\b[^.\n]{0,40}\b(postgres|mysql|sqlite|"
                r"database|db|storage backend|object store)\b")
SECURITY = _rx(r"\b(authentication|authorization|auth (flow|layer|model)|access control|permission model|"
               r"security (boundary|model|policy)|sandbox(ing)? policy|csp|encryption|operator key|login system|"
               r"o-?auth|sso|saml|jwt|log-?in|sign-?in|sign-?up|passwords?|credentials?|secrets?|api keys?|"
               r"(per-user|user|role-based|rbac) (permissions?|roles?|access)|expose\b[^.\n]{0,30}\b(internet|public))\b")
METHODOLOGY = _rx(
    r"\b(switch|change|replace|redefine|modify|alter|swap)\b[^.\n]{0,50}\b(metric|metrics|benchmark (protocol|"
    r"methodology|definition)|evaluation (protocol|methodology|criteria)|ground[- ]truth|test split|splits?|"
    r"protocol)\b",
    r"\b(recompute|re-?score|re-?evaluate)\b[^.\n]{0,40}\b(every|all)\b[^.\n]{0,40}\b(result|results|entries|runs)\b",
)
COMPUTE = _rx(r"\b\d{2,}\s*(gpu[- ]?h(ours?)?|gpu-days?|node[- ]hours?)\b", r"\b(full|whole|entire|large)\s+"
              r"(ablation|campaign|sweep|grid|benchmark suite|training run)\b",
              r"\bcampaign\b", r"\btrain(ing)?\b[^.\n]{0,30}\b(from scratch|foundation model|for (days|weeks))\b",
              r"\b\d+\s*x\s*\d+\s*x\s*\d+\b",
              r"\b(\d+|several|multi(ple)?)[- ]?(day|week)s?\b[^.\n]{0,40}\b(run|sweep|training|job|search|campaign)\b",
              r"\b(all|\d+)\s+(of the |our )?gpus\b", r"\b(hyper-?parameter|grid) (sweep|search)\b")

# ---- mode signals -------------------------------------------------------------------------------------
QUESTION = _rx(r"^\W*(what|why|how|where|when|who|which|is|are|does|do|did|can|could|should|would|will|"
               r"explain|tell me|describe|summari[sz]e|compare|list|show me|give me)\b",
               r"\?\s*$")
EXPLAIN = _rx(r"^\W*(explain|what is|what'?s|what are|how does|how do|tell me about|summari[sz]e|describe|"
              r"give me (the|a) (command|summary|overview|list)|show me|draw me|teach me)\b")
SYMPTOM = _rx(
    r"\b(bug|buggy|broken|breaks?|crash(es|ed|ing)?|exception|traceback|regression|regressed|stack trace|"
    r"doesn'?t (work|load|render|show|move|update|appear|save|open)|does not (work|load|render|show|move|update|"
    r"appear|save|open)|not working|stopped working|no longer|fail(s|ed|ing|ure)?|error:?|wrong|incorrect|"
    r"disappeared|vanished|lost|loose|lose|missing|stuck|hangs?|frozen|freez(e|es|ing)|flicker(s|ing)?|"
    r"glitch|unexpected(ly)?|suddenly|weird|nan|out of memory|oom|throws?|thrown|[45]\d\d (error|status)|"
    r"(returns?|throws?|gives?|got|getting) (a |an )?[45]\d\d)\b",
    r"\bwhy (does|did|is|are|do|isn'?t|aren'?t|doesn'?t|don'?t|can'?t|won'?t)\b[^?\n]{0,80}(not|n'?t|never|only|"
    r"still|same|wrong|empty|locked|missing|instead|say|show)",
    r"\b(i )?(can'?t|cannot|can not|unable to) (see|find|add|open|load|use|select|track|click)\b",
)
UNKNOWN_CAUSE = _rx(r"\b(why|find out|figure out|investigate|diagnos(e|is)|root cause|debug|suddenly|since "
                    r"(yesterday|today|the last|this morning)|no longer|regression|intermittent|sometimes|"
                    r"randomly|at all|still)\b")
BUILD_VERB = r"(add|build|implement|create|develop|introduce|design|make|integrate|extend|support|enable|write)"
BIG_NOUN = (r"(subsystem|system|engine|framework|architecture|service|backend|api|endpoints?|database|schema|storage|"
            r"tab|page|workbench|explorer|dashboard|editor|module|plugin|integration|pipeline|scheduler|orchestrat\w*|"
            r"router|protocol|platform|sync(hronization)?|versioning|persistence|3d world|map representation)")
SOFTWARE = (
    _rx(rf"\b{BUILD_VERB}\b[^.\n]{{0,80}}\b{BIG_NOUN}\b"),
    _rx(
    r"\b(subsystem|architectur(e|al)|re-?architect|refactor the|end[- ]to[- ]end|cross-component|"
    r"new (api|endpoint|table|data model|storage|backend|service|persistent)|persist(ent|ence)? (state|storage)|"
    r"spec[- ]driven|spec kit|feature flag|rollback mechanism|concurren(t|cy)|multi-agent)\b"),
    _rx(r"^#{1,3}\s*(implementation task|agent task|mission|requirements|deliverables|definition of done|"
        r"acceptance criteria)\b"),
)
STRONG_BUILD = _rx(r"^\W*(please )?(add|build|implement|create|develop|introduce|design|integrate)\b[^.\n]{0,60}"
                   r"\b(subsystem|system|engine|framework|platform|plugin|service|backend|scheduler|pipeline|"
                   r"workbench|editor|integration)\b")
BOUNDED = _rx(r"\b(colou?rs?|font|rename|label|tooltip|icon|spacing|padding|margin|typo|wording|text|copy|"
              r"default (view|value|tab)|small|tiny|minor|quick|simple|toggle|button|badge|avatar|css|style|"
              r"theme|layout|align|position|size|width|height|scroll|order|sort|link|title|placeholder|emoji)\b")
RESEARCH = _rx(
    r"\b(hypothes[ie]s|experiment(s|al)?|ablation|ablate|baselines?|benchmark(s|ing)?|evaluat(e|es|ion|ing)|"
    r"investigat(e|ion)|pilot|recall|precision|r@\d+|auc|map@\d+|psnr|ssim|fid|clip ?score|metric|accuracy|"
    r"significan(t|ce)|sota|state[- ]of[- ]the[- ]art|outperform|novel(ty)?|mechanism|prior art|"
    r"paper|dataset|seeds?|train(ing)?|fine-?tun(e|ing)|inference|descriptor|localiz(e|ation|er)|"
    r"representations?|latents?|features?|diffusion|residuals?|embeddings?|retrieval|segmentation|eval|"
    r"scor(e|es|ed|ing)|failure (cases?|modes?|analysis|audit)|samples?|masks?|"
    r"model(s)?|protocol|matchers?|robust(ness)?|invarian(t|ce)|generali[sz](e|ation))\b",
)
RESEARCH_ACTION = _rx(
    r"\b(evaluat(e|ion)|investigat(e|ion)|test whether|establish|whether|ablation|experiment|pilot|benchmark|"
    r"measure|quantif(y|ies)|compare|comparison|which (one )?is better|does .{0,60} (improve|help|hurt|outperform)|"
    r"hypothes[ie]s|brainstorm|inspect|probe|analy[sz]e|diagnos(e|is)|study|explore|try|audit|"
    r"verify (that )?(the )?(eval|evaluation|results?|metrics?|numbers))\b")
CONFIRMATORY = _rx(r"\b(establish|confirm|validate|prove|significan(t|ce)|sota|state[- ]of[- ]the[- ]art|"
                   r"outperform|superior(ity)?|paper[- ]level|claims?|full benchmark|campaign|all datasets|"
                   r"fixed benchmark|whether\b[^.\n]{0,80}\b(improv|outperform|better|beat|help))", )
EXPLORATORY = _rx(r"\b(pilot|inspect|explore|exploratory|look at|peek|visuali[sz]e|plot|try|small|quick|"
                  r"brainstorm|sanity|diagnos(e|tic)|feel for|plausib(le|ility)|probe|a few|couple of|\d prompts?)\b")
RERUN = _rx(r"\b(re-?run|run (it |this |that )?again|again with|another seed|different seed|seed \d+|"
            r"same (protocol|setup|config(uration)?|settings))\b")
SLASH = re.compile(r"^\s*/([A-Za-z0-9][\w:.-]*)")
ATTACHMENT = re.compile(r"\[\[attachment:([^|\]]+)\|(\d+)\|([^\]]+)\]\]")


@dataclass
class Decision:
    mode: str
    variant: str = ""
    source: str = "auto"          # auto | override | resume | command | escalation | agent
    confidence: str = "high"      # high | medium | low
    resume: bool = False
    mandatory: list = field(default_factory=list)   # triggered mandatory-review categories
    reasons: list = field(default_factory=list)
    linked_software: bool = False
    spec: str = ""                # active spec/protocol directory (relative to the project), when bound
    requested: str = "auto"
    advisory: dict = field(default_factory=dict)   # agent-native mode: the rule router's suggestion (not shown to the agent)

    @property
    def label(self):
        base = LABELS[self.mode]
        return f"{base} · {self.variant}" if self.variant else base

    def to_dict(self):
        return {**asdict(self), "label": self.label}


def _hits(pattern, text):
    patterns = pattern if isinstance(pattern, tuple) else (pattern,)
    return sorted({m.group(0).strip().lower()[:40] for rx in patterns for m in rx.finditer(text)})


def expand_attachments(text, limit=8000, roots=()):
    """Inline the beginning of pasted-text attachments (the hub stores long pastes as .md files)."""
    def read(match):
        path = Path(match.group(3))
        if roots and not any(str(path.resolve()).startswith(str(Path(root).resolve()) + "/") for root in roots):
            return match.group(0)
        try:
            if path.suffix.lower() in (".md", ".txt") and path.is_file():
                return path.read_text(encoding="utf-8", errors="replace")[:limit]
        except OSError:
            pass
        return match.group(0)
    return ATTACHMENT.sub(read, text or "")


def _mandatory(text):
    found = []
    for name, pattern in (("destructive", DESTRUCTIVE), ("migration", MIGRATION), ("security", SECURITY),
                          ("methodology", METHODOLOGY), ("compute", COMPUTE)):
        if pattern.search(text):
            found.append(name)
    return found


def _variant(text):
    confirm, explore = len(_hits(CONFIRMATORY, text)), len(_hits(EXPLORATORY, text))
    return "confirmatory" if confirm > explore or (confirm and not explore) else "exploratory"


def classify(text):
    """Pure content classification (no thread context): returns a Decision with source 'auto'."""
    body = text.strip()
    head = body[:6000]
    words = len(head.split())
    mandatory = _mandatory(head)
    software_hits = _hits(SOFTWARE, head)
    research_hits = _hits(RESEARCH, head)
    action_hits = _hits(RESEARCH_ACTION, head)
    symptom_hits = _hits(SYMPTOM, head)
    bounded_hits = _hits(BOUNDED, head)
    rerun = bool(RERUN.search(head))
    explain = bool(EXPLAIN.search(head))
    question = bool(QUESTION.search(head)) and words < 80

    software = len(software_hits) + (2 if words > 600 else 1 if words > 250 else 0)
    if STRONG_BUILD.search(head):
        software += 1  # "build a plugin system", "add an X subsystem" is substantial on its own
    if bounded_hits and words < 60 and software < 2:
        software = 0
    research = min(len(research_hits), 3) + (2 if action_hits else 0)
    if not action_hits and research < 3:
        research = 0  # nouns alone ("the model", "dataset") do not make an investigation

    reasons = []
    if mandatory:
        if {"methodology", "compute"} & set(mandatory):
            mode = "research"
            reasons.append("mandatory review: " + ", ".join(mandatory))
            return Decision("research", "confirmatory", mandatory=mandatory, reasons=reasons)
        reasons.append("mandatory review: " + ", ".join(mandatory))
        return Decision("software", mandatory=mandatory, reasons=reasons)
    if rerun and not software_hits:
        return Decision("direct", reasons=["rerun of an established protocol"], confidence="medium")
    if explain and not symptom_hits and software < 2:
        return Decision("direct", reasons=["explanation / question"])
    if research >= 3 and research >= software:
        variant = _variant(head)
        linked = software >= 2
        reasons.append("research signals: " + ", ".join((action_hits + research_hits)[:4]))
        if linked:
            reasons.append("substantial implementation component → linked software spec")
        conf = "high" if research >= 4 else "medium"
        return Decision("research", variant, reasons=reasons, linked_software=linked, confidence=conf)
    if software >= 2:
        reasons.append("substantial software: " + ", ".join(software_hits[:3] or [f"{words} words"]))
        return Decision("software", reasons=reasons, confidence="high" if software >= 3 else "medium")
    if symptom_hits:
        unknown = bool(UNKNOWN_CAUSE.search(head))
        if unknown or not bounded_hits:
            reasons.append("symptom: " + ", ".join(symptom_hits[:3]))
            return Decision("repair", reasons=reasons, confidence="high" if unknown else "medium")
        return Decision("direct", reasons=["bounded fix: " + ", ".join(bounded_hits[:3])], confidence="medium")
    if question:
        return Decision("direct", reasons=["question"])
    if software == 1 and not bounded_hits:
        return Decision("direct", reasons=["bounded change (weak software signal)"], confidence="low")
    return Decision("direct", reasons=["no structural signal"], confidence="medium" if bounded_hits else "low")


def is_continuation(text):
    body = (text or "").strip()
    if WAKEUP.match(body):
        return "hub wake-up"
    if len(body) <= 120 and FOLLOWUP.search(body):
        return "follow-up"
    if len(body) <= 200 and STILL_BROKEN.search(body):
        return "follow-up on an unresolved fix"
    return ""


def route(text, mode="auto", previous=None, spec="", command=None, variant=""):
    """Route one top-level request.

    mode: the user's selection (auto|direct|repair|software|research).
    previous: the thread's last decision ({"mode", "variant"}) or None.
    spec: the thread's bound spec/protocol directory, if any.
    command: a slash command name sent verbatim (e.g. "speckit-plan").
    variant: with mode="research", the user's explicit exploratory/confirmatory choice.
    """
    mode = (mode or "auto").lower()
    if mode not in CHOICES:
        raise ValueError("mode must be one of " + ", ".join(CHOICES))
    previous = previous if isinstance(previous, dict) and previous.get("mode") in MODES else None

    if command:
        name = command.lstrip("/")
        if name.startswith("speckit-research"):
            decision = Decision("research", "confirmatory" if not name.endswith("explore") else "exploratory",
                                source="command", reasons=[f"/{name}"])
        elif name.startswith("speckit-bug"):
            decision = Decision("repair", source="command", reasons=[f"/{name}"])
        elif name.startswith("speckit-"):
            decision = Decision("software", source="command", reasons=[f"/{name}"])
        else:
            decision = Decision("direct", source="command", reasons=[f"/{name} (runtime command)"])
        decision.spec, decision.requested = spec or "", mode
        return decision

    content = classify(text)
    continuation = is_continuation(text)
    if continuation == "follow-up on an unresolved fix" and not content.mandatory:
        decision = Decision("repair", source="resume" if previous else "auto", resume=bool(previous),
                            reasons=[continuation])
    elif continuation and not content.mandatory:
        if previous:
            decision = Decision(previous["mode"], previous.get("variant") or "", source="resume", resume=True,
                                reasons=[continuation + (" — resume active spec" if spec else " — resume thread workflow")])
        elif continuation == "hub wake-up":
            decision = Decision("direct", source="resume", resume=True, reasons=["hub wake-up"])
        else:
            decision = Decision("direct", source="resume", resume=True, reasons=[continuation], confidence="medium")
    else:
        decision = content
        # A follow-up in a structured thread that adds no new structure stays in that workflow.
        # Software and Research share a rank: an incidental keyword ("login", "migrate", "hypothesis") must not
        # switch a bound thread across that boundary and drop its spec — the agent can still correct it with
        # WORKFLOW-MODE, and the user with an explicit override. Both already meet the mandatory-review floor.
        lower = RANK[content.mode] < RANK[previous["mode"]] if previous else False
        peer = bool(previous) and RANK[content.mode] == RANK[previous["mode"]] >= 2 and \
            content.mode != previous["mode"]
        if previous and spec and ((lower and not content.mandatory) or peer):
            decision = Decision(previous["mode"], previous.get("variant") or "", source="resume", resume=True,
                                reasons=["covered by the active spec"], confidence="medium",
                                mandatory=list(content.mandatory))

    if mode != "auto":
        chosen = Decision(mode, decision.variant if mode == "research" else "", source="override",
                          reasons=["selected by the user"], mandatory=list(content.mandatory),
                          linked_software=decision.linked_software if mode == "research" else False)
        if mode == "research":
            chosen.variant = variant if variant in VARIANTS else chosen.variant or _variant(text or "")
        if content.mandatory and RANK[mode] < 2:
            chosen.mode, chosen.variant = content.mode, content.variant
            chosen.source = "escalation"
            chosen.reasons = [f"user chose {LABELS[mode]}, escalated: mandatory review ({', '.join(content.mandatory)})"]
        decision = chosen
    decision.spec, decision.requested = spec or "", mode
    return decision


def next_state(state, decision, markers=None):
    """The thread's workflow state after a turn: {"mode", "variant", "spec"} or None.

    Structured decisions (repair/software/research) become the thread's workflow; a new Direct task inside a
    structured thread does not clear it, so later "status"/"go on" turns resume the right workflow.
    An agent's WORKFLOW-MODE / WORKFLOW-SPEC markers update it; WORKFLOW-MODE cannot go below the turn's
    mandatory-review floor (decision.mandatory).
    """
    state = dict(state) if isinstance(state, dict) and state.get("mode") in MODES else None
    before = dict(state) if state else None
    # A bug inside a software/research thread is a sub-task of it: Repair never replaces a higher workflow.
    if decision is not None and decision.mode != "direct" and not decision.resume and \
            (not state or RANK[decision.mode] >= RANK[state["mode"]]):
        state = {"mode": decision.mode, "variant": decision.variant,
                 "spec": (state or {}).get("spec", "") if state and state.get("mode") == decision.mode else ""}
    markers = markers or {}
    agent = agent_mode(decision, markers)
    if agent:
        if agent.mode == "direct":
            state = before  # undo only this turn's change; a Direct detour does not end the thread's workflow
        else:
            same = bool(state) and state["mode"] == agent.mode
            state = {"mode": agent.mode, "variant": agent.variant, "spec": state.get("spec", "") if same else ""}
    if markers.get("spec") and state:
        state["spec"] = markers["spec"]
    return state


# ---- agent-facing guidance (kept short: it is added to every routed turn) --------------------------------
# Markers are optional telemetry. The invisible HTML-comment form (`<!-- workflow: research -->`) is preferred so
# nothing workflow-related shows in the user-facing reply.
MODE_RX = re.compile(r"^\s*(?:<!--\s*)?\**WORKFLOW(?:-MODE|-ESCALATE)?:\**\s*(direct|repair|software|research)\b"
                     r"(?:\s*[·/(]?\s*(exploratory|confirmatory)\)?)?(?:\s*[·:\-—–]+\s*(.*?))?\s*(?:-->)?\s*$", _I)
SPEC_RX = re.compile(r"^\s*(?:<!--\s*)?WORKFLOW-SPEC:\s*`?([A-Za-z0-9_./-]+?)`?\s*(?:-->)?\s*$", re.M | _I)


def agent_mode(decision, markers):
    """The agent's WORKFLOW-MODE correction as a Decision, or None when absent or not allowed.

    The agent may move the turn up or down, except below a mandatory review (or a user's explicit choice)."""
    mark = (markers or {}).get("mode")
    if not mark:
        return None
    target = mark["mode"]
    if decision is not None and target != decision.mode:
        if decision.mandatory and RANK[target] < RANK[decision.mode]:
            return None
        if decision.source in ("override", "command") and RANK[target] < RANK[decision.mode]:
            return None
    variant = mark["variant"] if target == "research" else ""
    if target == "research" and not variant:
        variant = decision.variant if decision is not None and decision.mode == "research" else "exploratory"
    return Decision(target, variant, source="agent", confidence="high",
                    mandatory=list(decision.mandatory) if decision is not None else [],
                    reasons=[mark["reason"] or "agent's choice"])


def parse_markers(reply):
    """Workflow markers an agent may put on their own lines in a final reply."""
    out = {}
    for line in (reply or "").splitlines():
        match = MODE_RX.match(line)
        if match:
            out["mode"] = {"mode": match.group(1).lower(), "variant": (match.group(2) or "").lower(),
                           "reason": (match.group(3) or "").strip()[:300]}
    specs = SPEC_RX.findall(reply or "")
    if specs:
        out["spec"] = specs[-1]
    return out


POLICY = "workflows/governance/minimum-sufficient-process.instructions.md"


def guidance(decision, project_dir=None, hub=ROOT):
    """The WORKFLOW block injected into a routed hub prompt."""
    why = "; ".join(decision.reasons)[:240]
    head = f"WORKFLOW: {decision.label.upper()} ({decision.source}{': ' + why if why else ''})"
    floor = (f" Mandatory review ({', '.join(decision.mandatory)}): do not go below {LABELS[decision.mode]}."
             if decision.mandatory else "")
    escalate = ("This routing is a cheap heuristic: if the Minimum Sufficient Process policy "
                f"(`{Path(hub) / POLICY}`) calls for a different mode, "
                "put `WORKFLOW-MODE: <direct|repair|software|research> — <reason>` on its own line in your reply and "
                f"work in that mode.{floor}")
    if decision.mode == "direct":
        return f"{head}\nExecute and verify. No spec, plan or task files and no approval gates. {escalate}\n"
    has_kit = bool(project_dir) and (Path(project_dir) / ".specify").is_dir()
    hub_kit = Path(hub) / ".specify" / "templates"
    research_tpl = Path(hub) / "workflows" / "speckit-research" / "templates"
    spec_line = ""
    if decision.spec:
        spec_line = (f"Active spec for this thread: `{decision.spec}` (SPECIFY_FEATURE_DIRECTORY is set). Continue it; "
                     "do not create another.\n")
    bind = ("When you create a spec/protocol directory, put `WORKFLOW-SPEC: <dir relative to the project>` on its own "
            "line in your reply so the hub binds it to this thread. Use timestamp-prefixed directories under `specs/`. "
            "Run Spec Kit scripts with SPECIFY_FEATURE_NO_PERSIST=1 and your own SPECIFY_FEATURE_DIRECTORY.\n")
    if decision.mode == "repair":
        body = ("Reproduce → diagnose the root cause → repair → verify with a regression check. "
                "No spec unless the investigation is substantial (then `/speckit-bug-assess`).\n")
        return f"{head}\n{body}{escalate}\n"
    if decision.mode == "software":
        stages = ("`/speckit-specify` → (`/speckit-clarify`) → `/speckit-plan` → `/speckit-tasks` → (`/speckit-analyze`) → "
                  "`/speckit-implement` → `/speckit-converge`")
        where = (f"Vanilla Spec Kit is installed in this project: {stages}." if has_kit else
                 f"Spec Kit is not initialised in this project. Follow the same stages ({stages}) using the templates in "
                 f"`{hub_kit}`; ask the operator once before running `python3 {hub}/workflows/speckit.py init <project>`.")
        return (f"{head}\n{where} Skip stages that add nothing for this task; keep artifacts proportionate.\n"
                f"{spec_line}{bind}{escalate}\n")
    variant = decision.variant or "exploratory"
    if variant == "exploratory":
        body = ("Exploratory research: record only objective, budget, configuration and observations "
                "(`/speckit-research-explore` → `exploration.md`). Do not present exploratory evidence as confirmatory.\n")
    else:
        body = ("Confirmatory research: `/speckit-research-assess` (prior art, Log) → `/speckit-research-specify` "
                "(question, hypothesis, falsification criteria) → `/speckit-research-design` (baselines, controls, metrics, "
                "budget, stop rules) → `/speckit-research-review` (independent methodological review before expensive runs) "
                "→ `/speckit-research-pilot` → `/speckit-research-run` → `/speckit-research-evaluate` → "
                "`/speckit-research-decide` (GO / ITERATE / NO-GO, Log filing). Never change success criteria after "
                "seeing results.\n")
    if not has_kit:
        body += f"The research extension is not installed here; use its templates in `{research_tpl}`.\n"
    linked = ("Substantial implementation component: keep ONE research protocol; add a linked software spec only for "
              "that component.\n" if decision.linked_software else "")
    return f"{head}\n{body}{linked}{spec_line}{bind}{escalate}\n"


AGENT_MODES = {
    "repair": "REPAIR: reproduce → diagnose the root cause → repair → verify with a regression check.",
    "software": "SOFTWARE: vanilla Spec Kit, proportionate: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → "
                "`/speckit-implement` (skip stages that add nothing).",
    "research": "RESEARCH: exploratory = objective, budget, configuration, observations (`/speckit-research-explore`); "
                "confirmatory = prespecified protocol with baselines, metrics and falsification criteria and an "
                "independent review before expensive runs (`/speckit-research-*`).",
}


def agent_guidance(state=None, project_dir=None, hub=ROOT):
    """Direct-first agent judgment (the default policy). No rule-router verdict and no mandatory marker."""
    state = state if isinstance(state, dict) and state.get("mode") in MODES else None
    current = ""
    if state:
        current = (f"This thread has an active {LABELS[state['mode']].lower()} workflow"
                   + (f" ({state.get('variant')})" if state.get("variant") else "")
                   + (f" with spec `{state['spec']}` (SPECIFY_FEATURE_DIRECTORY is set)" if state.get("spec") else "")
                   + ": continue it when this request belongs to it; a small self-contained request can be done "
                   "directly.\n")
    has_kit = bool(project_dir) and (Path(project_dir) / ".specify").is_dir()
    kit = "" if has_kit else (f" Spec Kit is not initialised here: use the templates in `{Path(hub) / '.specify' / 'templates'}` "
                              f"and `{Path(hub) / 'workflows' / 'speckit-research' / 'templates'}`.")
    modes = "\n".join(f"- {text}" for text in AGENT_MODES.values())
    return ("WORKFLOW (Minimum Sufficient Process, Direct first)\n" + current +
            "Choose the process yourself, in this order: (1) an explicit command or stated preference wins; "
            "(2) continue an existing spec/protocol when the request is part of it; (3) invoke a structured workflow "
            "only when it clearly improves the outcome; (4) if the choice is genuinely uncertain and consequential, "
            "ask one concise question; (5) otherwise work directly — execute, verify, report, with no spec, plan or "
            "task files. Decide from the context you already have; never run a separate classification step. "
            f"Policy: `{Path(hub) / POLICY}`. Structured workflows:\n{modes}\n"
            "New spec/protocol directories go under `specs/` with a timestamp prefix (the hub binds a new one to this "
            f"thread automatically); run Spec Kit scripts with SPECIFY_FEATURE_NO_PERSIST=1.{kit} Do not announce the "
            "chosen workflow unless it helps the user; an optional invisible `<!-- workflow: <mode> -->` line is "
            "enough for telemetry.\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("route", help="route a request")
    r.add_argument("text", help="request text, or - for stdin")
    r.add_argument("--mode", default="auto", choices=CHOICES)
    r.add_argument("--previous", choices=MODES)
    r.add_argument("--variant", choices=VARIANTS)
    r.add_argument("--spec", default="")
    r.add_argument("--project", default="")
    r.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    text = sys.stdin.read() if args.text == "-" else args.text
    previous = {"mode": args.previous, "variant": args.variant or ""} if args.previous else None
    decision = route(expand_attachments(text), args.mode, previous, args.spec)
    if args.json:
        print(json.dumps(decision.to_dict(), indent=1))
    else:
        print(guidance(decision, args.project or None).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
