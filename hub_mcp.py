#!/usr/bin/env python3
"""ProjectHub MCP server: research-log, project, scheduling and notification tools for one hub thread.

Transport: MCP over stdio (newline-delimited JSON-RPC 2.0). Python standard library only.
Environment (set by the coordinator when it registers this server for a thread):
  HUB_THREAD_ID   the private agent thread this server acts for (required for waits/runs/notify)
  HUB_DATA_DIR    hub data directory (log.json, log-assets/, projects.json); default <repo>/data
  HUB_AGENT_DIR   agent store directory (agents.sqlite3); default $HUB_DATA_DIR/agents
CLI (no MCP client needed): `hub_mcp.py tools`, `hub_mcp.py call <tool> '<json>' [--json]`; without HUB_THREAD_ID the
thread is taken from hubctl's HUB_JOB_TOKEN (the running turn).
Waits and background runs reuse the hub's persistent `watches`/`runs` tables, so the coordinator wakes the
same thread when they fire (exactly like hubctl). They can only be registered while that thread has a running
turn. See docs/HUB_TOOLS.md.
"""

from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# The protocol owns the real stdout; anything else that prints (imported modules, bugs) goes to stderr.
PROTOCOL_OUT = sys.stdout
sys.stdout = sys.stderr

import watches as waiters  # noqa: E402
from agent_chat import AgentStore, agent_file_refusal, agent_file_roots  # noqa: E402
from log import LogStore  # noqa: E402
import projects as hub_projects  # noqa: E402

SERVER_NAME = "projecthub"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LOG = logging.getLogger("hub-mcp")
INSTRUCTIONS = (
    "ProjectHub tools for this private hub thread. Research Log: log_search, log_get, hub_links. Projects and "
    "Atlas apps: list_projects. Persistent waiting: schedule_wakeup, wait_for_process/file/log/port, "
    "run_background, list_waits, cancel_wait, stop_background - after registering a wait, end your turn; the hub "
    "resumes this thread when it fires. Never sleep or poll. notify_user sends a toast. validate_components "
    "checks rich chat blocks before you send them."
)


class ToolError(Exception):
    """A tool failure the model should see as an isError result."""


def iso(ts):
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds") if ts else None


class Hub:
    """Resolves hub stores for the configured thread. Stores are re-read per call (they change underneath)."""

    def __init__(self, environ=None):
        environ = os.environ if environ is None else environ
        self.data = Path(environ.get("HUB_DATA_DIR") or ROOT / "data").expanduser()
        self.agent_dir = Path(environ.get("HUB_AGENT_DIR") or self.data / "agents").expanduser()
        raw = str(environ.get("HUB_THREAD_ID", "")).strip()
        self.thread = int(raw) if raw.isdigit() else None
        # CLI fallback inside a per-turn shell: hubctl's HUB_JOB_TOKEN identifies the thread when no id is given.
        self.token = "" if self.thread is not None else str(environ.get("HUB_JOB_TOKEN", "")).strip()
        self._store = None
        self._log = (None, None)
        hub_projects.load_custom(self.data / "projects.json")

    # ---- stores ----
    def store(self):
        if self._store is None:
            if not (self.agent_dir / "agents.sqlite3").is_file():
                raise ToolError(f"The hub agent store was not found at {self.agent_dir} (HUB_AGENT_DIR). "
                                "Waits, runs and notifications are unavailable.")
            self._store = AgentStore(self.agent_dir)
        return self._store

    def log(self):
        path = self.data / "log.json"
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            raise ToolError(f"No research log found at {path} (HUB_DATA_DIR).")
        if self._log[0] != stamp:
            self._log = (stamp, LogStore(path, self.data / "log-assets"))
        return self._log[1]

    def need_thread(self):
        if self.thread is None and self.token:
            with self.store().connect() as db:
                row = db.execute("SELECT thread FROM jobs WHERE token=? AND status='running'", (self.token,)).fetchone()
            if not row:
                raise ToolError("HUB_JOB_TOKEN does not match a running turn, so nothing was registered.")
            self.thread = int(row[0])
        if self.thread is None:
            raise ToolError("HUB_THREAD_ID is not set: this server is not attached to a hub thread, "
                            "so nothing can be registered.")
        return self.thread

    def running_job(self, db):
        """The running turn of this thread - the same rule hubctl enforces with HUB_JOB_TOKEN."""
        thread = self.need_thread()
        row = db.execute("SELECT * FROM jobs WHERE thread=? AND status='running' ORDER BY id DESC LIMIT 1",
                         (thread,)).fetchone()
        if not row:
            raise ToolError(f"Thread {thread} has no running turn, so nothing was registered. Waits, background "
                            "runs and notifications can only be created during an active turn of this thread.")
        return dict(row)

    def thread_row(self, db):
        row = db.execute("SELECT * FROM threads WHERE id=?", (self.need_thread(),)).fetchone()
        if not row:
            raise ToolError(f"Thread {self.thread} does not exist in the hub store.")
        return dict(row)

    def default_cwd(self, project):
        directory = hub_projects.project_directory(project or "")
        if directory:
            return str(directory)
        configured = os.environ.get("HUB_AGENT_CWD")
        if configured and Path(configured).expanduser().is_dir():
            return str(Path(configured).expanduser())
        return str(Path.home())


# ---------------------------------------------------------------- research log

def _clip(text, limit):
    text = str(text or "")
    return text if len(text) <= limit else text[:limit].rstrip() + " ..."


def _entry_link(number):
    return {"markdown": f"log#{number}", "href": f"#log/{number}"}


LOG_REF = re.compile(r"^\s*(?:log)?#(\d+)\s*$", re.I)


def log_search(hub, args):
    store = hub.log()
    limit = args.get("limit", 10)
    query = args.get("query", "").strip()
    wanted = {key: args.get(key) for key in ("kind", "project", "evidence", "status") if args.get(key)}
    entries = [e for e in store.entries if all(str(e.get(k, "")).lower() == str(v).lower() for k, v in wanted.items())]
    ref = LOG_REF.match(query)
    if ref:
        entries = [e for e in entries if e["number"] == int(ref.group(1))]
        terms = []
    else:
        terms = [t for t in re.split(r"\s+", query.lower()) if t]
    scored = []
    for entry in entries:
        fields = (
            (entry.get("title", ""), 5),
            (" ".join(entry.get("tags", [])), 3),
            (entry.get("summary", "") + " " + entry.get("direction", ""), 2),
            (" ".join(f"{b.get('id', '')} {b.get('name', '')} {b.get('summary', '')}" for b in entry.get("blocks", []))
             + " " + entry.get("body", ""), 1),
        )
        matched, score = 0, 0
        for term in terms:
            hits = [weight for text, weight in fields if term in str(text).lower()]
            if hits:
                matched += 1
                score += max(hits)
        if terms and not matched:
            continue
        scored.append((matched, score, entry["number"], entry))
    scored.sort(key=lambda item: (-item[0], -item[1], -item[2]))
    results = []
    for matched, score, _number, entry in scored[:limit]:
        results.append({
            "number": entry["number"], "link": f"log#{entry['number']}", "title": entry["title"],
            "kind": entry["kind"], "status": entry["status"], "evidence": entry["evidence"],
            "verdict": entry.get("verdict", ""), "project": entry.get("project", ""),
            "tags": entry.get("tags", []), "updated_at": entry.get("updated_at", ""),
            "summary": _clip(entry.get("summary", ""), 500),
            **({"matched_terms": matched, "all_terms_matched": matched == len(terms)} if terms else {}),
        })
    lines = [f"{len(results)} of {len(scored)} matching entries" + (f" for '{query}'" if query else "") + ":"]
    for item in results:
        verdict = f", {item['verdict']}" if item["verdict"] else ""
        lines.append(f"- {item['link']} [{item['kind']}; {item['status']}; evidence {item['evidence']}{verdict}] "
                     f"{item['title']}\n  {_clip(item['summary'], 240)}")
    if not results:
        lines.append("(none) - try fewer or different words, or omit filters.")
    return "\n".join(lines), {"query": query, "total": len(scored), "results": results}


LOG_SECTIONS = ("summary", "contract", "blocks", "interventions", "results", "limitations", "next_steps", "artifacts",
                "prior_art", "relations", "images", "diagrams", "body", "comments")
DEFAULT_SECTIONS = ("summary", "contract", "blocks", "interventions", "results", "limitations", "next_steps",
                    "artifacts", "prior_art", "relations", "images")
ASSET_IN_TEXT = re.compile(r"(?:log-asset:|/?log-assets/)([A-Za-z0-9_-][A-Za-z0-9._/-]*\.(?:png|jpe?g|webp|gif|svg))", re.I)


def _images(store, entry):
    images, seen = [], set()

    def add(relative, title="", caption="", origin=""):
        if relative in seen or store.asset_file(relative) is None:
            return
        seen.add(relative)
        images.append({"ref": f"log-asset:{relative}", "url": f"/log-assets/{relative}", "title": title,
                       "caption": _clip(caption, 300), "origin": origin,
                       "exists": store.asset_file(relative).is_file()})

    for diagram in entry.get("diagrams", []):
        if diagram.get("format") == "image" and diagram.get("path"):
            add(diagram["path"], diagram.get("title", ""), diagram.get("caption", ""), "diagram")
    root = str(store.assets.resolve()) + "/"
    for artifact in entry.get("artifacts", []):
        path = str(artifact.get("path", ""))
        if path.startswith(root):
            add(path[len(root):], artifact.get("label", ""), "", "artifact")
    for match in ASSET_IN_TEXT.finditer(entry.get("body", "")):
        add(match.group(1), "", "", "body")
    return images


def log_get(hub, args):
    store = hub.log()
    number = args["number"]
    entry = store.get(number)
    if entry is None:
        raise ToolError(f"log#{number} does not exist. Use log_search to find entry numbers.")
    sections = args.get("sections") or list(DEFAULT_SECTIONS)
    body_chars = args.get("max_body_chars", 8000)
    out = {key: entry.get(key) for key in ("number", "title", "kind", "status", "evidence", "verdict", "project",
                                           "direction", "tags", "created_at", "updated_at", "rev")}
    out["link"] = _entry_link(number)
    if "summary" in sections:
        out["summary"] = entry.get("summary", "")
    if "contract" in sections:
        out["contract"] = entry.get("contract", {})
    if "blocks" in sections:
        out["blocks"] = [{"id": b.get("id"), "name": b.get("name"), "summary": b.get("summary", ""),
                          "origin": b.get("origin", ""), "source": b.get("source", "")} for b in entry.get("blocks", [])]
    if "interventions" in sections:
        out["interventions"] = [{k: i.get(k, "") for k in ("id", "block", "title", "change", "observable", "basis")}
                                for i in entry.get("interventions", [])]
    if "results" in sections:
        out["results"] = [{**t, "rows": t.get("rows", [])[:50], "rows_total": len(t.get("rows", []))}
                          for t in entry.get("results", [])]
    for key in ("limitations", "next_steps", "artifacts", "prior_art"):
        if key in sections:
            out[key] = entry.get(key, [])
    if "relations" in sections:
        out["parents"] = [{"number": p["number"], "link": f"log#{p['number']}", "relation": p.get("relation"),
                           "block": p.get("block", ""), "title": p.get("title", ""), "kind": p.get("kind", "")}
                          for p in entry.get("parents", [])]
        out["children"] = [{**c, "link": f"log#{c['number']}"} for c in entry.get("children", [])]
    if "images" in sections:
        out["images"] = _images(store, entry)
    if "diagrams" in sections:
        out["diagrams"] = [{"title": d.get("title", ""), "caption": d.get("caption", ""), "format": d.get("format"),
                            **({"source": _clip(d.get("source", ""), 6000)} if d.get("format") == "mermaid" else
                               {"ref": f"log-asset:{d.get('path', '')}"})} for d in entry.get("diagrams", [])]
    else:
        out["diagram_titles"] = [d.get("title") or d.get("format") for d in entry.get("diagrams", [])]
    if "body" in sections:
        body = entry.get("body", "")
        out["body"] = body[:body_chars]
        out["body_truncated"] = len(body) > body_chars
        out["body_chars"] = len(body)
    if "comments" in sections:
        out["comments"] = [{k: c.get(k) for k in ("id", "author", "text", "created_at")}
                           for c in entry.get("comments", [])][-30:]
    text = (f"log#{number}: {entry['title']} [{entry['kind']}; {entry['status']}; evidence {entry['evidence']}"
            + (f"; verdict {entry['verdict']}" if entry.get("verdict") else "") + "]\n"
            + json.dumps(out, ensure_ascii=False))
    return text, out


# ---------------------------------------------------------------- projects and links

def _launcher_apps():
    """Atlas/project apps from the hub launcher; empty if server.py cannot be imported."""
    try:
        import server as hub_server
        launcher = hub_server.Launcher()
    except Exception as error:  # server.py is optional for this tool
        LOG.warning("launcher unavailable: %s", error)
        return {}, f"launcher unavailable ({type(error).__name__})"
    apps = {}
    for item in launcher.projects():
        app = launcher.apps.get(item["id"])
        apps[item["id"]] = {"name": item["name"], "description": item["description"], "state": item["state"],
                            "url": item["url"], "port": app.port if app else None,
                            "directory": str(app.project) if app else None}
    return apps, ""


def list_projects(hub, args):
    apps, warning = _launcher_apps()
    rows = []
    for key, (name, directory) in list(hub_projects.PROJECTS.items()):
        row = {"id": key, "name": name, "kind": "project", "directory": str(directory),
               "directory_exists": Path(directory).is_dir(),
               "description": hub_projects.DESCRIPTIONS.get(key, ""),
               "links": {"hub": "#projects", "target": f"project:{key}"}}
        if key in apps:
            app = apps.pop(key)
            row["kind"] = "project+app"
            row["app"] = {k: app[k] for k in ("name", "description", "state", "url", "port")}
            row["links"]["launch"] = f"POST /api/projects/{key}/launch"
        rows.append(row)
    for key, app in apps.items():
        rows.append({"id": key, "name": app["name"], "kind": "app", "directory": app["directory"],
                     "description": app["description"],
                     "app": {k: app[k] for k in ("name", "description", "state", "url", "port")},
                     "links": {"hub": "#projects", "target": f"project:{key}",
                               "launch": f"POST /api/projects/{key}/launch"}})
    lines = [f"{len(rows)} projects/apps (kind: project = agent project badge with a directory; app = Atlas/web app "
             "on the Projects tab; state 'ready' means the app is running now):"]
    for row in rows:
        app = row.get("app")
        extra = f" | app {app['state']}" + (f" {app['url']}" if app.get("url") else "") if app else ""
        lines.append(f"- {row['id']}: {row['name']} [{row['kind']}] {row['directory'] or ''}{extra}")
    if warning:
        lines.append(f"Note: {warning}; only project badges are listed.")
    return "\n".join(lines), {"projects": rows, **({"warning": warning} if warning else {})}


LINK_KINDS = ("log", "thread", "issue", "todo", "note", "project", "log-asset")


def hub_links(hub, args):
    kind, ident = args["kind"], str(args["id"]).strip()
    link = {"kind": kind, "id": ident}
    if kind == "log":
        match = re.match(r"^(?:log)?#?(\d+)$", ident, re.I)
        if not match:
            raise ToolError("id must be an entry number such as 12 or log#12.")
        number = int(match.group(1))
        entry = hub.log().get(number)
        if entry is None:
            raise ToolError(f"log#{number} does not exist.")
        link.update(markdown=f"log#{number}", href=f"#log/{number}", target=f"log#{number}", title=entry["title"])
    elif kind == "thread":
        if not ident.isdigit():
            raise ToolError("id must be a thread number.")
        with hub.store().connect() as db:
            row = db.execute("SELECT id,channel,title FROM threads WHERE id=?", (int(ident),)).fetchone()
        if not row:
            raise ToolError(f"Thread {ident} does not exist.")
        href = f"#chat/{row['channel']}/thread/{row['id']}"
        link.update(markdown=f"[{row['title']}]({href})", href=href, title=row["title"])
    elif kind == "issue":
        if not ident.lstrip("#").isdigit():
            raise ToolError("id must be an issue number.")
        number = int(ident.lstrip("#"))
        try:
            issues = json.loads((hub.data / "issues.json").read_text()).get("issues", [])
        except (OSError, ValueError, AttributeError):
            issues = []
        found = next((i for i in issues if isinstance(i, dict) and i.get("number") == number), None)
        if issues and not found:
            raise ToolError(f"Issue #{number} does not exist.")
        link.update(markdown=f"[issue #{number}](#issues/{number})", href=f"#issues/{number}",
                    title=(found or {}).get("title", ""))
    elif kind in ("todo", "note"):
        route = "tasks" if kind == "todo" else "notes"
        link.update(markdown=f"[{kind} {ident}](#{route}/{ident})", href=f"#{route}/{ident}")
    elif kind == "project":
        rows = list_projects(hub, {})[1]["projects"]
        row = next((r for r in rows if r["id"] == ident), None)
        if not row:
            raise ToolError(f"Unknown project or app '{ident}'. Use list_projects.")
        link.update(markdown=f"[{row['name']}](project:{row['id']})", href="#projects", target=f"project:{row['id']}",
                    title=row["name"],
                    launch=row["links"].get("launch", ""), app_url=(row.get("app") or {}).get("url"))
    elif kind == "log-asset":
        relative = ident.removeprefix("log-asset:").removeprefix("/log-assets/").removeprefix("log-assets/")
        file = hub.log().asset_file(relative)
        if file is None or not file.is_file():
            raise ToolError(f"No log asset image '{relative}' under {hub.data / 'log-assets'}.")
        link.update(markdown=f"![{file.name}](/log-assets/{relative})", href=f"/log-assets/{relative}",
                    ref=f"log-asset:{relative}")
    link.setdefault("target", link.get("ref") or link["href"])  # value for `links` items / metrics href
    text = f"{kind} {ident}: markdown `{link['markdown']}` · href `{link['href']}`" + \
        (f" · component ref `{link['ref']}`" if link.get("ref") else "") + \
        (f" · app {link['app_url']}" if link.get("app_url") else "")
    return text, link


# ---------------------------------------------------------------- waits, runs, notifications

def _watch_record(row):
    params = json.loads(row["params"]) if isinstance(row["params"], str) else row["params"]
    now = time.time()
    record = {"id": row["id"], "kind": row["kind"], "state": row["state"], "note": params.get("note", ""),
              "created_at": iso(row["created"]), "expires_at": iso(row["expires"]),
              "expires_in_seconds": max(0, round(row["expires"] - now)) if row["state"] == "armed" else 0,
              "params": {k: v for k, v in params.items() if k != "note"}}
    if row["state"] != "armed":
        record.update(finished_at=iso(row["finished"]), outcome=row["outcome"])
    return record


def _describe(record):
    params, kind = record["params"], record["kind"]
    what = {
        "timer": lambda: f"timer fires at {record['expires_at']}",
        "exit": lambda: f"wake when PID {params.get('pid')} exits",
        "file": lambda: f"wake when {params.get('path')} exists",
        "log": lambda: f"wake when \"{params.get('contains')}\" appears in {params.get('path')}",
        "stall": lambda: f"wake if {params.get('path')} has no new output for {waiters.duration(params.get('seconds', 0))}",
        "port": lambda: f"wake when 127.0.0.1:{params.get('port')} accepts connections",
    }.get(kind, lambda: kind)()
    run = f" (run #{params['run']})" if "run" in params else ""
    return f"watch #{record['id']} [{kind}]{run}: {what}; expires {record['expires_at']}" + \
        (f"; note: {record['note']}" if record["note"] else "")


def _arm(hub, specs):
    """Arm specs through AgentStore.arm_specs in one transaction; return (registered records, hub messages)."""
    for spec in specs:
        try:
            waiters.build(spec, time.time())
        except ValueError as error:
            raise ToolError(f"Invalid wait: {error} Nothing was registered.")
    store = hub.store()
    with store.transaction() as db:
        job = hub.running_job(db)
        last_watch = db.execute("SELECT coalesce(max(id),0) FROM watches").fetchone()[0]
        last_event = db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
        store.arm_specs(db, job, specs)
        rows = db.execute("SELECT * FROM watches WHERE thread=? AND id>? ORDER BY id", (job["thread"], last_watch)).fetchall()
        notes = [r["text"] for r in db.execute("SELECT text FROM events WHERE job=? AND id>? AND kind='status' ORDER BY id",
                                               (job["id"], last_event))]
    return [_watch_record(row) for row in rows], notes


def _wait_result(records, notes):
    if not records:
        raise ToolError("Nothing was registered. Hub said: " + (" | ".join(notes) or "no reason given") +
                        " Do not tell the user you are waiting unless an existing watch id covers it (see list_waits).")
    lines = ["Registered (persistent; survives browser/server/worker restarts):"]
    lines += ["- " + _describe(r) for r in records]
    lines.append("When it fires, the hub posts a [Hub wake-up] message in THIS thread and resumes this same session. "
                 "End your turn now (do not sleep or poll), tell the user exactly which watch id(s) you registered, "
                 "and do not end with TASK_STATUS: DONE (that cancels active watches).")
    return "\n".join(lines), {"registered": records, "hub_messages": notes}


def _with_common(spec, args):
    if args.get("note"):
        spec["note"] = args["note"]
    if args.get("max_seconds"):
        spec["max_seconds"] = args["max_seconds"]
    return spec


def schedule_wakeup(hub, args):
    seconds, at = args.get("seconds"), args.get("at")
    if (seconds is None) == (at is None):
        raise ToolError("Give exactly one of seconds or at. Nothing was registered.")
    if at is not None:
        try:
            when = datetime.fromisoformat(at.replace("Z", "+00:00"))
        except ValueError:
            raise ToolError("at must be an ISO 8601 time such as 2026-12-07T18:30:00+02:00. Nothing was registered.")
        if when.tzinfo is None:
            when = when.astimezone()
        seconds = round(when.timestamp() - time.time())
        if not 10 <= seconds <= waiters.LIMIT_SECONDS:
            raise ToolError(f"at must be between 10 s and 24 h from now (it is {seconds} s away). Nothing was registered.")
    spec = {"kind": "timer", "seconds": seconds}
    if args.get("note"):
        spec["note"] = args["note"]
    return _wait_result(*_arm(hub, [spec]))


def wait_for_process(hub, args):
    spec = {"kind": "exit", "pid": args["pid"]}
    for key in ("status_file", "log"):
        if args.get(key):
            spec[key] = args[key]
    return _wait_result(*_arm(hub, [_with_common(spec, args)]))


def wait_for_file(hub, args):
    return _wait_result(*_arm(hub, [_with_common({"kind": "file", "path": args["path"]}, args)]))


def wait_for_log(hub, args):
    return _wait_result(*_arm(hub, [_with_common({"kind": "log", "path": args["path"], "contains": args["contains"]}, args)]))


def wait_for_port(hub, args):
    return _wait_result(*_arm(hub, [_with_common({"kind": "port", "port": args["port"]}, args)]))


def run_background(hub, args):
    command = args["command"]
    if not command or not all(isinstance(part, str) and part and "\0" not in part for part in command):
        raise ToolError("command must be a non-empty list of strings (argv). Nothing was started.")
    store = hub.store()
    extra = []
    if args.get("stall_seconds"):
        extra.append({"kind": "stall", "seconds": args["stall_seconds"]})
    if args.get("contains"):
        extra.append({"kind": "log", "contains": args["contains"]})
    for spec in extra:
        try:
            waiters.build({**spec, "path": "/run.log"}, time.time())
        except ValueError as error:
            raise ToolError(f"Invalid wake condition: {error} Nothing was started.")
    if args.get("max_seconds"):
        try:
            waiters.build({"kind": "exit", "pid": 2, "max_seconds": args["max_seconds"]}, time.time())
        except ValueError as error:
            raise ToolError(f"Invalid max_seconds: {error} Nothing was started.")
    with store.connect() as db:
        job = hub.running_job(db)
        thread = hub.thread_row(db)
        armed = db.execute("SELECT count(*) FROM watches WHERE thread=? AND state='armed'", (job["thread"],)).fetchone()[0]
        last_watch = db.execute("SELECT coalesce(max(id),0) FROM watches").fetchone()[0]
    needed = 1 + len(extra)
    if armed + needed > waiters.MAX_ARMED_PER_THREAD:
        raise ToolError(f"This thread already has {armed} active watches (limit {waiters.MAX_ARMED_PER_THREAD}); "
                        f"a run needs {needed}. Cancel some with cancel_wait first. Nothing was started.")
    cwd = args.get("cwd") or hub.default_cwd(thread.get("project"))
    cwd_path = Path(cwd).expanduser()
    if not cwd_path.is_absolute() or not cwd_path.is_dir():
        raise ToolError(f"cwd must be an existing absolute directory (got {cwd}). Nothing was started.")
    if args.get("note"):
        extra = [{**spec, "note": args["note"]} for spec in extra]
    try:
        info = store.ctl_run(job["token"], list(command), cwd=str(cwd_path), extra=extra,
                             max_seconds=args.get("max_seconds"))
    except ValueError as error:
        raise ToolError(f"{error} Nothing was started.")
    with store.connect() as db:
        rows = [row for row in db.execute("SELECT * FROM watches WHERE thread=? AND id>? ORDER BY id",
                                          (job["thread"], last_watch))
                if json.loads(row["params"]).get("run") == info["run"]]
        if not args.get("wake_on_exit", True):
            for row in rows:
                if row["kind"] == "exit" and row["state"] == "armed":
                    db.execute("UPDATE watches SET state='cancelled',finished=?,outcome=? WHERE id=?",
                               (time.time(), "Agent asked not to be woken on exit.", row["id"]))
                    AgentStore._event(db, job, "status", f"Watch #{row['id']} cancelled: the agent asked not to be "
                                                         f"woken when run #{info['run']} exits.")
            rows = [db.execute("SELECT * FROM watches WHERE id=?", (row["id"],)).fetchone() for row in rows]
    records = [_watch_record(row) for row in rows]
    armed_records = [r for r in records if r["state"] == "armed"]
    data = {"run": info["run"], "pid": info["pid"], "log": info["log"], "status_file": info["status_file"],
            "cwd": str(cwd_path), "command": list(command), "watches": records}
    lines = [f"Started run #{info['run']} (PID {info['pid']}) in {cwd_path}. Log: {info['log']}; exit code file: "
             f"{info['status_file']}."]
    if armed_records:
        lines.append("Registered wake-ups (persistent):")
        lines += ["- " + _describe(r) for r in armed_records]
        lines.append("End your turn now (do not sleep or poll); the hub resumes this thread with the evidence. "
                     "Tell the user the run number and watch id(s).")
    else:
        lines.append("No wake-up is registered for this run (wake_on_exit=false and no other condition): the hub "
                     "will NOT resume this thread when it ends. Check it later with list_waits.")
    return "\n".join(lines), data


def list_waits(hub, args):
    thread = hub.need_thread()
    with hub.store().connect() as db:
        overview = AgentStore.watch_overview(db, thread)
        rows = db.execute("SELECT * FROM watches WHERE thread=? ORDER BY id DESC LIMIT 30", (thread,)).fetchall()
        running = db.execute("SELECT id FROM jobs WHERE thread=? AND status='running' LIMIT 1", (thread,)).fetchone()
    records = [_watch_record(row) for row in rows]
    active = [r for r in records if r["state"] == "armed"]
    finished = [r for r in records if r["state"] != "armed"][: args.get("finished_limit", 10)]
    lines = [f"Thread {thread}: {len(active)} active watch(es)" + ("" if running else " (no turn is running now)")]
    lines += ["- " + _describe(r) for r in active]
    if finished:
        lines.append("Recently finished:")
        lines += [f"- watch #{r['id']} [{r['kind']}] {r['state']} {r.get('finished_at')}: {r.get('outcome', '')}"
                  + (f" (note: {r['note']})" if r["note"] else "") for r in finished]
    if overview["runs"]:
        lines.append("Background runs:")
        lines += [f"- run #{r['id']} PID {r['pid']} {r['state']}: {r['command'][:120]} (log {r['log']})" for r in overview["runs"]]
    return "\n".join(lines), {"thread": thread, "turn_running": bool(running), "active": active,
                              "finished": finished, "runs": overview["runs"]}


def cancel_wait(hub, args):
    number = args["id"]
    store = hub.store()
    with store.transaction() as db:
        job = hub.running_job(db)
        row = db.execute("SELECT * FROM watches WHERE id=? AND thread=?", (number, job["thread"])).fetchone()
        if not row:
            raise ToolError(f"Watch #{number} does not belong to this thread.")
        if row["state"] != "armed":
            raise ToolError(f"Watch #{number} is already {row['state']} ({row['outcome']}); nothing to cancel.")
        db.execute("UPDATE watches SET state='cancelled',finished=?,outcome='Cancelled by the agent.' WHERE id=?",
                   (time.time(), number))
        AgentStore._event(db, job, "status", f"Watch #{number} cancelled by the agent. It will not wake the thread.")
        record = _watch_record(db.execute("SELECT * FROM watches WHERE id=?", (number,)).fetchone())
    return f"Cancelled watch #{number} [{record['kind']}]. It will not wake this thread.", {"cancelled": record}


def stop_background(hub, args):
    store = hub.store()
    with store.connect() as db:
        job = hub.running_job(db)
    try:
        store.ctl_kill(job["token"], args["run"])
    except ValueError as error:
        raise ToolError(str(error))
    return (f"Sent SIGTERM to run #{args['run']}'s process group (if it was still running). Its exit watch will "
            "fire and wake this thread unless you cancel it."), {"run": args["run"], "signalled": True}


NOTIFY_LEVELS = ("info", "success", "warning", "error")


def notify_user(hub, args):
    store = hub.store()
    with store.connect() as db:
        job = hub.running_job(db)
    payload = {"title": args["title"], "message": args.get("message", ""), "level": args.get("level", "info")}
    # One atomic write (text, data and the stream cursor together) so live SSE clients never see a half-written row.
    store.record(job, "notify", "notify:" + os.urandom(6).hex(), text=json.dumps(payload, ensure_ascii=False),
                 status=payload["level"], data=payload)
    return f"Notification queued for the operator: [{payload['level']}] {payload['title']}", {"notified": payload, "job": job["id"]}


def _nvidia(args, timeout=10):
    try:
        result = subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=timeout,
                                stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return None, "nvidia-smi is not installed or not on PATH"
    except subprocess.TimeoutExpired:
        return None, f"nvidia-smi timed out after {timeout} s"
    if result.returncode != 0:
        return None, (result.stdout + result.stderr).strip()[:500] or f"nvidia-smi exited {result.returncode}"
    return [[cell.strip() for cell in line.split(",")] for line in result.stdout.strip().splitlines() if line.strip()], ""


def _num(value):
    try:
        return float(value) if "." in value else int(value)
    except (TypeError, ValueError):
        return None


def gpu_status(hub, args):
    rows, error = _nvidia(["--query-gpu=index,uuid,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                           "--format=csv,noheader,nounits"])
    if rows is None:
        return f"GPU status unavailable: {error}", {"available": False, "error": error, "gpus": []}
    gpus, by_uuid = [], {}
    for row in rows:
        if len(row) < 7:
            continue
        gpu = {"index": _num(row[0]), "name": row[2], "utilization_pct": _num(row[3]), "memory_used_mib": _num(row[4]),
               "memory_total_mib": _num(row[5]), "temperature_c": _num(row[6]), "processes": []}
        by_uuid[row[1]] = gpu
        gpus.append(gpu)
    procs, proc_error = _nvidia(["--query-compute-apps=gpu_uuid,pid,process_name,used_memory",
                                 "--format=csv,noheader,nounits"])
    for row in procs or []:
        if len(row) >= 4 and row[0] in by_uuid:
            by_uuid[row[0]]["processes"].append({"pid": _num(row[1]), "name": row[2], "memory_mib": _num(row[3])})
    lines = [f"{len(gpus)} GPU(s):"]
    for gpu in gpus:
        lines.append(f"- GPU {gpu['index']} {gpu['name']}: {gpu['utilization_pct']}% util, {gpu['memory_used_mib']}/"
                     f"{gpu['memory_total_mib']} MiB, {gpu['temperature_c']} C, {len(gpu['processes'])} process(es)")
        lines += [f"    PID {p['pid']} {p['name']} {p['memory_mib']} MiB" for p in gpu["processes"]]
    data = {"available": True, "gpus": gpus}
    if procs is None:
        data["process_error"] = proc_error
    return "\n".join(lines), data


def validate_components(hub, args):
    try:
        import rich_components
        validate = rich_components.validate
    except Exception as error:
        raise ToolError(f"Validator unavailable: rich_components.py could not be loaded ({type(error).__name__}: "
                        f"{error}). Components were not checked.")
    problems = validate(args["markdown"])
    problems = [p for p in problems if p.get("errors")] if isinstance(problems, list) else problems
    file_warnings = _unservable_files(hub, rich_components, args["markdown"])
    tail = ["", "File warnings (the hub will not show these; use a file inside a registered project folder or "
                "`log-asset:<path>`):"] + [f"- {w}" for w in file_warnings] if file_warnings else []
    if not problems:
        return "\n".join(["All rich component blocks are valid."] + tail), \
            {"ok": True, "problems": [], "file_warnings": file_warnings}
    lines = [f"{len(problems)} invalid block(s):"]
    for p in problems:
        lines.append(f"- block {p.get('index')} ({p.get('type')}): " + "; ".join(map(str, p.get("errors", []))))
    return "\n".join(lines + tail), {"ok": False, "problems": problems, "file_warnings": file_warnings}


FILE_KEYS = {"src", "base", "path", "source"}


def _unservable_files(hub, rich_components, markdown):
    """Files referenced by component blocks that the hub file viewer would refuse (same rule as server.py)."""
    try:
        with hub.store().connect() as db:
            project = hub.thread_row(db).get("project") or ""
    except ToolError:
        return []  # no thread context (plain CLI): paths cannot be checked
    roots = agent_file_roots(hub.default_cwd(project), hub.data / "log-assets")
    private = Path(os.path.realpath(hub.agent_dir))
    found = []

    def walk(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "source" and value.get("type") == "mermaid":
                    continue  # nested mermaid block: diagram text, not a file
                if key in FILE_KEYS and isinstance(item, str):
                    found.append(item)
                elif key == "text" and isinstance(item, str):
                    scan(item)  # tabs/details sections may embed fenced blocks
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    def scan(text):
        for _line, info, body, _closed in rich_components.fences(text):
            if info == "mermaid":
                continue
            try:
                walk(json.loads(body))
            except ValueError:
                continue

    scan(markdown)
    warnings = []
    for ref in dict.fromkeys(found):
        if re.match(r"^(https?:|data:|log-asset:|log#|project:|#|mailto:)", ref.strip()) or "\n" in ref:
            continue
        candidate = Path(ref).expanduser()
        real = Path(os.path.realpath(candidate if candidate.is_absolute() else roots[0] / candidate))
        if agent_file_refusal(real, roots, private):
            warnings.append(f"{ref}: outside this thread's project folder, the registered project folders and the "
                            "log assets (or a hidden path)")
        elif not real.exists():
            warnings.append(f"{ref}: file not found")
    return warnings


# ---------------------------------------------------------------- tool registry

def _s(description, **extra):
    return {"type": "string", "description": description, **extra}


def _i(description, **extra):
    return {"type": "integer", "description": description, **extra}


def _n(description, **extra):
    return {"type": "number", "description": description, **extra}


NOTE = _s("Why you are waiting / what to do on wake-up; shown to you in the wake-up message.", maxLength=300)
MAX_SECONDS = _n("Give up (and wake you with a timeout) after this many seconds. Default 21600 (6 h), max 86400.",
                 minimum=10, maximum=waiters.LIMIT_SECONDS)
WAIT_TAIL = ("Persistent: stored in the hub database and evaluated by the hub coordinator for free (no model cost); "
             "survives browser, server and worker restarts. When it fires, the hub posts a [Hub wake-up] message with "
             "evidence in this same thread and resumes this session. Only works during a running turn of this thread. "
             "After calling it, end your turn instead of sleeping/polling. Limits: 10 active watches and 20 wake-ups "
             "per thread.")
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}


def _obj(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


TOOLS = [
    {"name": "log_search", "title": "Search the Research Log", "handler": log_search, "annotations": READ_ONLY,
     "description": "Search the ProjectHub Research Log (the project's research knowledge graph) by words in title, "
                    "tags, summary, blocks and body. Returns entry number, title, kind, status, evidence, verdict, "
                    "summary and the link 'log#N' to cite in replies. Empty query lists the most recent entries. "
                    "Use before claiming prior results, and cite log#N.",
     "inputSchema": _obj({
         "query": _s("Words to match (case-insensitive; entries matching more words rank first), or 'log#N'.",
                     maxLength=300),
         "kind": _s("Filter by entry kind.", enum=["direction", "prior-art", "method", "intervention", "experiment",
                                                  "diagnosis", "insight", "decision", "correction"]),
         "project": _s("Filter by project id (see list_projects)."),
         "evidence": _s("Filter by evidence status.", enum=["proposed", "preliminary", "supported", "inconclusive",
                                                           "contradicted", "superseded"]),
         "status": _s("Filter by execution status.", enum=["proposed", "running", "done", "abandoned"]),
         "limit": _i("Maximum results (default 10).", minimum=1, maximum=50)})},
    {"name": "log_get", "title": "Read a Research Log entry", "handler": log_get, "annotations": READ_ONLY,
     "description": "Read one Research Log entry compactly: summary, contract (inputs/outputs/success criteria), "
                    "pipeline blocks, interventions, result tables, limitations, next steps, artifacts, prior art, "
                    "parent/child relations and image refs. Image refs are 'log-asset:<path>' strings usable directly "
                    "as `src` in rich chat components. Request 'diagrams' for Mermaid sources and 'body' for the long "
                    "report text.",
     "inputSchema": _obj({
         "number": _i("Entry number N (from log#N).", minimum=1),
         "sections": {"type": "array", "items": {"type": "string", "enum": list(LOG_SECTIONS)}, "uniqueItems": True,
                      "description": "Sections to include. Default: all except diagrams, body and comments."},
         "max_body_chars": _i("Truncate body to this many characters (default 8000).", minimum=200, maximum=60000)},
         ["number"])},
    {"name": "list_projects", "title": "List hub projects and Atlas apps", "handler": list_projects,
     "annotations": {**READ_ONLY, "openWorldHint": False},
     "description": "List ProjectHub projects (id, name, working directory, description) and the interactive "
                    "Atlas/web apps on the Projects tab (state, live URL when running, port). Use to find a project's "
                    "directory or to point the user to an interactive app instead of describing spatial data in text.",
     "inputSchema": _obj({})},
    {"name": "hub_links", "title": "Build a hub link", "handler": hub_links, "annotations": READ_ONLY,
     "description": "Return the canonical internal link for a hub object, verified to exist: markdown to paste "
                    "into your reply, the in-app href, the `target` for `links` component items / metrics `href` (e.g. "
                    "log#12, project:<id>), and for log assets the 'log-asset:<path>' ref for image components. Never hand-craft hub links you have not verified.",
     "inputSchema": _obj({"kind": _s("Object kind.", enum=list(LINK_KINDS)),
                          "id": _s("Identifier: entry/thread/issue number, todo/note id, project id, or log asset "
                                   "relative path.")}, ["kind", "id"])},
    {"name": "schedule_wakeup", "title": "Schedule a wake-up", "handler": schedule_wakeup, "annotations": WRITE,
     "description": "Wake this thread later: after `seconds` or at an ISO time `at` (10 s to 24 h ahead). " + WAIT_TAIL,
     "inputSchema": _obj({"seconds": _n("Delay in seconds (10 to 86400).", minimum=10, maximum=waiters.LIMIT_SECONDS),
                          "at": _s("Absolute ISO 8601 time, e.g. 2026-12-07T18:30:00+02:00 (local time if no offset)."),
                          "note": NOTE})},
    {"name": "wait_for_process", "title": "Wake when a process exits", "handler": wait_for_process, "annotations": WRITE,
     "description": "Wake this thread when an already-running process (PID) exits. Prefer run_background for new "
                    "commands (it records the exit code). " + WAIT_TAIL,
     "inputSchema": _obj({"pid": _i("Process id to watch.", minimum=2, maximum=4194304),
                          "status_file": _s("Optional absolute path of a file that will hold the exit code."),
                          "log": _s("Optional absolute log path whose tail is included as evidence."),
                          "note": NOTE, "max_seconds": MAX_SECONDS}, ["pid"])},
    {"name": "wait_for_file", "title": "Wake when a file appears", "handler": wait_for_file, "annotations": WRITE,
     "description": "Wake this thread when a file or directory exists (e.g. a checkpoint or results file). " + WAIT_TAIL,
     "inputSchema": _obj({"path": _s("Path to wait for (absolute recommended; ~ expanded).", maxLength=500),
                          "note": NOTE, "max_seconds": MAX_SECONDS}, ["path"])},
    {"name": "wait_for_log", "title": "Wake when text appears in a log", "handler": wait_for_log, "annotations": WRITE,
     "description": "Wake this thread when new output containing `contains` is appended to a log file (only text "
                    "written after registration counts). The tail of the log is included as evidence. " + WAIT_TAIL,
     "inputSchema": _obj({"path": _s("Log file path.", maxLength=500),
                          "contains": _s("Exact text to wait for, e.g. 'epoch 10' or 'Traceback'.", minLength=1,
                                         maxLength=200),
                          "note": NOTE, "max_seconds": MAX_SECONDS}, ["path", "contains"])},
    {"name": "wait_for_port", "title": "Wake when a port opens", "handler": wait_for_port, "annotations": WRITE,
     "description": "Wake this thread when 127.0.0.1:<port> accepts TCP connections (e.g. a server finished "
                    "starting). " + WAIT_TAIL,
     "inputSchema": _obj({"port": _i("TCP port on 127.0.0.1.", minimum=1, maximum=65535),
                          "note": NOTE, "max_seconds": MAX_SECONDS}, ["port"])},
    {"name": "run_background", "title": "Run a command in the background", "handler": run_background,
     "annotations": {**WRITE, "openWorldHint": True},
     "description": "Start a long command detached and supervised (own process group, log file, exit-code file) and "
                    "wake this thread when it exits or crashes (non-zero exit is reported as a crash), optionally "
                    "also when its log stalls or shows given text. Same as `hubctl run`. " + WAIT_TAIL,
     "inputSchema": _obj({
         "command": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                     "description": "argv list, e.g. [\"python\", \"train.py\", \"--epochs\", \"10\"]. For shell "
                                    "syntax use [\"bash\", \"-lc\", \"cmd1 && cmd2\"]."},
         "cwd": _s("Absolute working directory. Default: this thread's project directory."),
         "note": NOTE,
         "wake_on_exit": {"type": "boolean", "description": "Wake when the process exits (default true)."},
         "stall_seconds": _n("Also wake if the log gets no new output for this long (30 to 86400).", minimum=30,
                             maximum=waiters.LIMIT_SECONDS),
         "contains": _s("Also wake when this text appears in the log, e.g. 'Traceback'.", maxLength=200),
         "max_seconds": MAX_SECONDS}, ["command"])},
    {"name": "list_waits", "title": "List waits and runs", "handler": list_waits, "annotations": READ_ONLY,
     "description": "List this thread's active watches (id, kind, expiry, note), recently finished ones with "
                    "outcomes, and background runs with their state. Use it to verify what is actually registered.",
     "inputSchema": _obj({"finished_limit": _i("How many finished watches to show (default 10).", minimum=0,
                                               maximum=30)})},
    {"name": "cancel_wait", "title": "Cancel a wait", "handler": cancel_wait,
     "annotations": {**WRITE, "destructiveHint": True, "idempotentHint": True},
     "description": "Cancel one of this thread's active watches by id so it will not wake the thread. Only during "
                    "a running turn.",
     "inputSchema": _obj({"id": _i("Watch id (from list_waits or the registration result).", minimum=1)}, ["id"])},
    {"name": "stop_background", "title": "Stop a background run", "handler": stop_background,
     "annotations": {**WRITE, "destructiveHint": True},
     "description": "Send SIGTERM to the process group of a run started with run_background in this thread. Its "
                    "exit watch then fires and wakes the thread; cancel it with cancel_wait if not wanted.",
     "inputSchema": _obj({"run": _i("Run number from run_background.", minimum=1)}, ["run"])},
    {"name": "notify_user", "title": "Notify the operator", "handler": notify_user, "annotations": WRITE,
     "description": "Show the operator a toast / browser notification from this thread (e.g. a long job finished, "
                    "input needed, a result worth seeing now). Use sparingly; your normal reply already notifies "
                    "when the turn ends. Only during a running turn.",
     "inputSchema": _obj({"title": _s("Short headline (max 120 chars).", minLength=1, maxLength=120),
                          "message": _s("One or two sentences (max 1000 chars).", maxLength=1000),
                          "level": _s("Severity (default info).", enum=list(NOTIFY_LEVELS))}, ["title"])},
    {"name": "gpu_status", "title": "GPU status", "handler": gpu_status, "annotations": {**READ_ONLY, "idempotentHint": False},
     "description": "Current GPUs on this machine via nvidia-smi: utilization, memory used/total, temperature and "
                    "compute processes. Check before launching GPU jobs. Reports unavailability gracefully.",
     "inputSchema": _obj({})},
    {"name": "validate_components", "title": "Validate rich chat components", "handler": validate_components,
     "annotations": READ_ONLY,
     "description": "Validate the rich component fenced blocks (chart, table, metrics, images, compare, overlay, "
                    "sources, links, artifact, mermaid ...) in a markdown reply draft against the hub schema before "
                    "sending it. Returns per-block errors, and warns about referenced files the hub cannot show "
                    "(outside the thread's project folder, the registered project folders and the log assets, hidden, or "
                    "missing). See the projecthub-presentation skill for the schemas.",
     "inputSchema": _obj({"markdown": _s("The reply markdown (or just the blocks) to check.", maxLength=200000)},
                         ["markdown"])},
]
TOOL_INDEX = {tool["name"]: tool for tool in TOOLS}


# ---------------------------------------------------------------- argument checking

TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def check_args(schema, args):
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("arguments must be a JSON object.")
    props = schema.get("properties", {})
    unknown = sorted(set(args) - set(props))
    if unknown:
        raise ToolError(f"Unknown argument(s): {', '.join(unknown)}. Allowed: {', '.join(props) or 'none'}.")
    for name in schema.get("required", []):
        if args.get(name) in (None, ""):
            raise ToolError(f"Missing required argument: {name}.")
    clean = {}
    for name, value in args.items():
        spec = props[name]
        if value is None:
            continue
        kind = spec["type"]
        if kind == "integer" and isinstance(value, float) and value.is_integer():
            value = int(value)
        if isinstance(value, bool) and kind != "boolean" or not isinstance(value, TYPES[kind]):
            raise ToolError(f"{name} must be of type {kind}.")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError(f"{name} must be one of: {', '.join(map(str, spec['enum']))}.")
        if kind in ("integer", "number") and not spec.get("minimum", value) <= value <= spec.get("maximum", value):
            raise ToolError(f"{name} must be between {spec.get('minimum')} and {spec.get('maximum')}.")
        if kind == "string" and not spec.get("minLength", 0) <= len(value) <= spec.get("maxLength", 10 ** 7):
            raise ToolError(f"{name} must be {spec.get('minLength', 0)} to {spec.get('maxLength')} characters.")
        if kind == "array":
            item = spec.get("items", {})
            if len(value) < spec.get("minItems", 0):
                raise ToolError(f"{name} needs at least {spec['minItems']} item(s).")
            for element in value:
                if not isinstance(element, TYPES[item.get("type", "string")]):
                    raise ToolError(f"Every item of {name} must be a {item.get('type', 'string')}.")
                if "enum" in item and element not in item["enum"]:
                    raise ToolError(f"{name} items must be among: {', '.join(item['enum'])}.")
        clean[name] = value
    return clean


# ---------------------------------------------------------------- JSON-RPC / MCP

class Server:
    def __init__(self, hub=None, out=None):
        self.hub = hub or Hub()
        self.out = out or PROTOCOL_OUT
        self.protocol = PROTOCOL_VERSIONS[0]
        self.initialized = False

    def send(self, message):
        self.out.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.out.flush()

    def tool_list(self):
        return [{"name": t["name"], "title": t["title"], "description": t["description"],
                 "inputSchema": t["inputSchema"], "annotations": t["annotations"]} for t in TOOLS]

    def call(self, params):
        name = params.get("name") if isinstance(params, dict) else None
        tool = TOOL_INDEX.get(name)
        if tool is None:
            raise RpcError(-32602, f"Unknown tool: {name}")
        try:
            args = check_args(tool["inputSchema"], params.get("arguments"))
            text, data = tool["handler"](self.hub, args)
            return {"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": False}
        except ToolError as error:
            return {"content": [{"type": "text", "text": f"Error: {error}"}],
                    "structuredContent": {"error": str(error)}, "isError": True}
        except Exception as error:
            LOG.error("tool %s failed:\n%s", name, traceback.format_exc())
            message = f"Internal error in {name}: {type(error).__name__}: {error}"
            return {"content": [{"type": "text", "text": message}], "structuredContent": {"error": message},
                    "isError": True}

    def handle(self, message):
        """Return a response dict for a request, or None for notifications/responses."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        method, ident = message.get("method"), message.get("id")
        is_request = "id" in message and method is not None
        if method is None:  # a response to something we never send; ignore
            return None
        try:
            result = self.dispatch(method, message.get("params") or {})
        except RpcError as error:
            if not is_request:
                return None
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": error.code, "message": str(error)}}
        except Exception as error:
            LOG.error("method %s failed:\n%s", method, traceback.format_exc())
            if not is_request:
                return None
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32603, "message": f"Internal error: {error}"}}
        return {"jsonrpc": "2.0", "id": ident, "result": result} if is_request else None

    def dispatch(self, method, params):
        if method == "initialize":
            requested = params.get("protocolVersion") if isinstance(params, dict) else None
            self.protocol = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return {"protocolVersion": self.protocol,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "title": "ProjectHub", "version": SERVER_VERSION},
                    "instructions": INSTRUCTIONS}
        if method == "notifications/initialized":
            self.initialized = True
            return None
        if method.startswith("notifications/"):
            return None
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.tool_list()}
        if method == "tools/call":
            return self.call(params)
        if method in ("resources/list", "prompts/list"):
            raise RpcError(-32601, f"Method not supported: {method}")
        raise RpcError(-32601, f"Method not found: {method}")

    def serve(self, stream):
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                self.send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                continue
            if isinstance(message, list):
                replies = [r for r in (self.handle(m) for m in message) if r is not None]
                if replies:
                    self.send(replies)
                continue
            reply = self.handle(message)
            if reply is not None:
                self.send(reply)


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def cli(argv):
    """`hub_mcp.py tools` / `hub_mcp.py call <tool> ['<json args>'] [--json]` - same tools without an MCP client."""
    out = PROTOCOL_OUT
    if argv[0] == "tools":
        for tool in TOOLS:
            first = re.split(r"(?<!e\.g)(?<!i\.e)\.\s", tool["description"], maxsplit=1)[0].rstrip(".")
            out.write(f"{tool['name']}: {first}.\n")
        return 0
    usage = "usage: hub_mcp.py tools | hub_mcp.py call <tool> ['<json arguments>'] [--markdown FILE|-] [--json]\n"
    if argv[0] != "call" or len(argv) < 2:
        sys.stderr.write(usage)
        return 2
    as_json = "--json" in argv
    rest = [a for a in argv[1:] if a != "--json"]
    markdown = None
    if "--markdown" in rest:
        # `--markdown -` (stdin, e.g. a heredoc) or a file: the reply draft for validate_components, no JSON quoting.
        index = rest.index("--markdown")
        if index + 1 >= len(rest):
            sys.stderr.write(usage)
            return 2
        source = rest[index + 1]
        del rest[index:index + 2]
        try:
            markdown = sys.stdin.read() if source == "-" else Path(source).expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            sys.stderr.write(f"hub_mcp: cannot read the markdown: {error}\n")
            return 2
    try:
        arguments = json.loads(rest[1]) if len(rest) > 1 else {}
    except json.JSONDecodeError as error:
        sys.stderr.write(f"hub_mcp: arguments must be one JSON object: {error}\n")
        return 2
    if markdown is not None:
        if not isinstance(arguments, dict):
            sys.stderr.write("hub_mcp: arguments must be one JSON object\n")
            return 2
        arguments["markdown"] = markdown
    try:
        result = Server(Hub()).call({"name": rest[0], "arguments": arguments})
    except RpcError as error:
        sys.stderr.write(f"hub_mcp: {error}\n")
        return 2
    if as_json:
        out.write(json.dumps(result.get("structuredContent"), ensure_ascii=False, indent=1) + "\n")
    else:
        out.write(result["content"][0]["text"] + "\n")
    return 1 if result.get("isError") else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(stream=sys.stderr, level=logging.INFO if os.environ.get("HUB_MCP_DEBUG") else logging.WARNING,
                        format="hub-mcp %(levelname)s %(message)s")
    if argv:
        return cli(argv)
    hub = Hub()
    LOG.info("starting for thread %s, data %s, agents %s", hub.thread, hub.data, hub.agent_dir)
    try:
        Server(hub).serve(sys.stdin)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
