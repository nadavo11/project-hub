"""ProjectHub glue for the adaptive workflow router (see docs/WORKFLOWS.md).

The router (workflow_router.py) is pure; this module applies the rollout flag, keeps the per-thread state,
validates spec bindings, builds the agent environment and renders a bound spec for the UI.

HUB_WORKFLOW_ROUTER:
  off     no routing, no events, no picker (exact pre-integration behaviour)
  shadow  (default) record and show the automatic decision; inject guidance only for an explicit user choice
          or a speckit-* command
  on      inject the guidance block for every routed turn
  agent   architecture C: the agent selects its own workflow (Direct first) from a short policy block; the rule
          router still runs but is advisory only (recorded, never shown to the agent, never a floor). Explicit user
          choices and speckit-* commands behave as in "on". Action safety comes from workflow_guard, not routing.
"""
import json
import os
import re
import time
from pathlib import Path

import workflow_router as router

FLAGS = ("off", "shadow", "on", "agent")
CHOICES = ("", "direct", "repair", "software", "research", "research:exploratory", "research:confirmatory")
SPEC_FILES = ("spec.md", "plan.md", "tasks.md", "exploration.md", "assessment.md", "protocol.md", "review.md",
              "pilot.md", "results.md", "decision.md", "research.md", "data-model.md", "quickstart.md")
CANONICAL = {"spec.md", "protocol.md", "exploration.md", "assessment.md"}
SLASH = re.compile(r"^\s*/([A-Za-z0-9][\w:.-]*)(?:\s|$)")
TASK = re.compile(r"^\s*[-*]\s*\[( |x|X)\]", re.M)


def flag():
    value = (os.environ.get("HUB_WORKFLOW_ROUTER") or "shadow").strip().lower()
    return value if value in FLAGS else "shadow"


def load_state(raw):
    if isinstance(raw, dict):
        return raw
    try:
        state = json.loads(raw) if raw else None
    except ValueError:
        return None
    return state if isinstance(state, dict) and state.get("mode") in router.MODES else None


def split_choice(choice):
    mode, _, variant = (choice or "").partition(":")
    return (mode or "auto"), variant


def decide(job, project_dir=None, attachments=None):
    """Route one job. Returns (decision or None, guidance block to inject or '')."""
    current = flag()
    if current == "off":
        return None, ""
    state = load_state(job.get("workflow_state"))
    mode, variant = split_choice(job.get("workflow") or "")
    if mode not in router.CHOICES:
        mode, variant = "auto", ""
    text = job.get("text") or ""
    match = SLASH.match(text)
    command = match.group(1) if match else None
    roots = [path for path in (attachments, project_dir) if path]
    decision = router.route(router.expand_attachments(text, roots=roots), mode, state, (state or {}).get("spec", ""),
                            command=command, variant=variant)
    if current == "agent":
        return agent_decision(decision, state, mode, variant, project_dir)
    explicit = decision.source in ("override", "escalation") or (command or "").startswith("speckit-")
    inject = current == "on" or (explicit and decision.source != "command")
    block = router.guidance(decision, project_dir) if inject and decision.source != "command" else ""
    return decision, block


def agent_decision(advisory, state, mode, variant, project_dir):
    """Architecture C. The turn starts in the thread's workflow (or Direct); the agent's marker decides the rest."""
    if advisory.source == "command":
        return advisory, ""
    if mode != "auto":
        # An explicit choice is honoured without the rule router's mandatory-review escalation (the guard covers
        # consequential actions); the agent may still escalate it.
        chosen = router.Decision(mode, variant if mode == "research" else "", source="override",
                                 reasons=["selected by the user"], spec=(state or {}).get("spec", ""), requested=mode)
        if mode == "research" and not chosen.variant:
            chosen.variant = advisory.variant or "exploratory"
        chosen.advisory = _advice(advisory)
        return chosen, router.guidance(chosen, project_dir)
    base = router.Decision(state["mode"] if state else "direct", (state or {}).get("variant", ""),
                           source="agent", resume=bool(state), confidence="medium",
                           reasons=["agent selects the workflow" + (" — thread workflow kept" if state else "")],
                           spec=(state or {}).get("spec", ""), requested="auto")
    base.advisory = _advice(advisory)
    return base, router.agent_guidance(state, project_dir)


def _advice(decision):
    return {key: getattr(decision, key) for key in ("mode", "variant", "source", "confidence", "mandatory", "reasons")}


def event_data(decision, injected):
    data = decision.to_dict()
    data.update({"flag": flag(), "injected": bool(injected), "category": "workflow"})
    return data


def valid_spec(project_dir, spec):
    """A WORKFLOW-SPEC binding is accepted only for an existing artifact directory inside the project."""
    if not project_dir or not spec or not isinstance(spec, str) or len(spec) > 300:
        return ""
    root = Path(project_dir).resolve()
    path = (root / spec).resolve()
    if path == root or root not in path.parents or not path.is_dir():
        return ""
    if not any((path / name).is_file() for name in CANONICAL):
        return ""
    return str(path.relative_to(root))


TELEMETRY = re.compile(r"^[ \t]*<!--\s*workflow(?:-spec)?:[^\n]*?-->[ \t]*\n?", re.M | re.I)


def strip_telemetry(reply):
    """Remove invisible workflow telemetry lines before a reply is shown or stored."""
    return TELEMETRY.sub("", reply).rstrip() if isinstance(reply, str) else reply


SKILL_DIRS = (".github/skills", ".claude/skills", ".agents/skills")
COMMAND_NAME = re.compile(r"^[A-Za-z0-9][\w.-]{0,63}$")


def _frontmatter(text):
    """Flat `key: value` pairs of a SKILL.md front matter (quoted and folded values; nested maps ignored)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if match:
            key, value = match.group(1).lower(), match.group(2).strip()
            out[key] = value
        elif key and line.startswith((" ", "\t")) and out.get(key) not in (None, ""):
            out[key] += " " + line.strip()
        elif key and line.startswith((" ", "\t")):
            key = None
    return {k: v.strip().strip("'\"").replace("''", "'") for k, v in out.items()}


def project_commands(project_dir):
    """Slash commands installed in a project as agent skills (e.g. Spec Kit's /speckit-*), read from disk."""
    if not project_dir:
        return []
    found = {}
    for folder in SKILL_DIRS:
        root = Path(project_dir) / folder
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*/SKILL.md")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")[:20000]
            except OSError:
                continue
            meta = _frontmatter(text)
            name = meta.get("name") or path.parent.name
            if not COMMAND_NAME.match(name) or name in found:
                continue
            hint = meta.get("argument-hint") or ("[arguments]" if "$ARGUMENTS" in text else "")
            found[name] = {"name": name, "description": meta.get("description", "")[:600], "hint": hint,
                           "source": "skill", "support": "prompt", "scope": "project",
                           "path": str(path.relative_to(project_dir))}
    return list(found.values())


def normalize_command(text, names=None):
    """`/speckit.plan args` → `/speckit-plan args`: Spec Kit's dot names map to the installed skill names."""
    match = re.match(r"^(\s*)/(speckit(?:\.[A-Za-z0-9-]+)+)(?=\s|$)", text or "")
    if not match:
        return text
    name = match.group(2).replace(".", "-")
    if names is not None and name not in names:
        return text
    return f"{match.group(1)}/{name}{text[match.end():]}"


def spec_dirs(project_dir):
    """Names of the directories under specs/ (snapshot taken before a turn)."""
    root = Path(project_dir) / "specs" if project_dir else None
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root and root.is_dir() else []


def new_spec(project_dir, before):
    """The single spec/protocol directory under specs/ created during this turn (absent from `before`), or ''."""
    if not project_dir or before is None:
        return ""
    root = Path(project_dir) / "specs"
    if not root.is_dir():
        return ""
    known = set(before)
    found = [path for path in root.iterdir() if path.is_dir() and path.name not in known
             and any((path / name).is_file() for name in CANONICAL)]
    return valid_spec(project_dir, str(found[0].relative_to(Path(project_dir)))) if len(found) == 1 else ""


def _mode_for_spec(project_dir, spec):
    path = Path(project_dir) / spec
    if (path / "exploration.md").is_file():
        return {"mode": "research", "variant": "exploratory", "reason": "new exploration log"}
    if (path / "protocol.md").is_file() or (path / "assessment.md").is_file():
        return {"mode": "research", "variant": "confirmatory", "reason": "new research protocol"}
    return {"mode": "software", "variant": "", "reason": "new spec"}


def after_turn(state, decision, reply, project_dir=None, before=None):
    """New thread state and the agent's accepted correction (Decision or None) after a completed turn.

    Markers are optional under `agent`/`on`: a spec directory created during the turn binds itself. `before` is the
    spec_dirs() snapshot taken when the turn started; in shadow mode nothing binds without an explicit marker."""
    markers = router.parse_markers(reply)
    if "spec" in markers:
        markers["spec"] = valid_spec(project_dir, markers["spec"])
        if not markers["spec"]:
            markers.pop("spec")
    if "spec" not in markers and not (load_state(state) or {}).get("spec"):
        spec = new_spec(project_dir, before) if flag() in ("on", "agent") else ""
        if spec:
            markers["spec"] = spec
            markers.setdefault("mode", _mode_for_spec(project_dir, spec))
    agent = router.agent_mode(decision, markers)
    new = router.next_state(load_state(state), decision, markers)
    if new is not None:
        new["updated"] = time.time()
    return new, agent


def host_env(state, project_dir=None):
    """Environment for the agent process: never persist feature.json; point Spec Kit at the bound feature."""
    env = {"SPECIFY_FEATURE_NO_PERSIST": "1"}
    spec = valid_spec(project_dir, (load_state(state) or {}).get("spec", "")) if project_dir else ""
    if spec:
        env["SPECIFY_FEATURE_DIRECTORY"] = str(Path(project_dir).resolve() / spec)
    return env


def spec_view(project_dir, state, limit=60000):
    """The thread's bound spec/protocol, rendered from the canonical files on disk (never a copy)."""
    state = load_state(state)
    spec = valid_spec(project_dir, (state or {}).get("spec", "")) if state else ""
    if not spec:
        return {"bound": False, "workflow": state}
    root = Path(project_dir).resolve() / spec
    files, budget = [], limit
    for name in SPEC_FILES:
        path = root / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        entry = {"name": name, "size": len(text), "updated": path.stat().st_mtime,
                 "text": text[:max(0, budget)], "truncated": len(text) > budget}
        budget -= len(entry["text"])
        if name == "tasks.md":
            marks = TASK.findall(text)
            entry["tasks"] = {"done": sum(mark.lower() == "x" for mark in marks), "total": len(marks)}
        files.append(entry)
    return {"bound": True, "workflow": state, "spec": spec, "path": str(root), "files": files}
