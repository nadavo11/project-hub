"""Private, durable agent threads. Shared workspace content is never agent input."""

from contextlib import contextmanager
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
import secrets
import sqlite3
import time
import uuid

import projects as hub_projects
import watches as waiters
import workflow_hub
import secret_redaction
from log import wants_log_reminder


SPAWN_BLOCK = re.compile(r"```spawn-json\s*(\{.*?\})\s*```", re.S)
ATTACHMENT_LIMIT = 800000
MAX_SPAWN_PER_TURN = 5
MAX_CHILDREN = 20  # per Astra tree, all depths
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")


def agent_file_roots(cwd, log_assets):
    """Folders whose files agent replies may show inline (file viewer and validate_components share this).

    The thread's working directory comes first (relative paths resolve against it), then the log assets, every
    registered project folder (built-in and projects.json badges, since research artifacts often live in a sibling
    project) and HUB_RICH_ROOTS. All are realpaths; the filesystem root, $HOME and its ancestors are never roots.
    """
    candidates = [cwd, log_assets]
    candidates += [directory for _name, directory in list(hub_projects.PROJECTS.values())]
    candidates += [item for item in os.environ.get("HUB_RICH_ROOTS", "").split(os.pathsep) if item.strip()]
    home = Path(os.path.realpath(Path.home()))
    roots = []
    for item in candidates:
        if not item:
            continue
        root = Path(os.path.realpath(Path(item).expanduser()))
        if home.is_relative_to(root):
            continue  # a thread without a project falls back to $HOME, which must never be browsable
        if root != Path(root.anchor) and root not in roots and (not roots or root.is_dir()):
            roots.append(root)
    return roots


def agent_file_refusal(real, roots, private):
    """Why `real` (a realpath) may not be shown inline, or None. Hidden parts below the root and the private
    agent store are always refused."""
    if real.is_relative_to(private):
        return "outside"
    for root in roots:
        if real.is_relative_to(root) and not any(part.startswith(".") for part in real.relative_to(root).parts):
            return None
    return "outside"

BACKENDS = {
    "copilot": "Copilot",
    "agy": "Antigravity",
    "claude": "Claude Code",
    "codex": "Codex",
}
BACKEND_TITLES = {
    "copilot": "GitHub Copilot",
    "agy": "Antigravity (agy)",
    "claude": "Claude Code",
    "codex": "OpenAI Codex",
}
BACKEND_ALIASES = {
    "copilot": "copilot",
    "github-copilot": "copilot",
    "agy": "agy",
    "antigravity": "agy",
    "claude": "claude",
    "claude-code": "claude",
    "claudecode": "claude",
    "codex": "codex",
    "openai-codex": "codex",
}
BACKEND_ENV = {
    "copilot": "HUB_COPILOT",
    "agy": "HUB_AGY",
    "claude": "HUB_CLAUDE",
    "codex": "HUB_CODEX",
}
# Aliases accepted by `claude --model`; Claude Code has no machine-readable model listing.
CLAUDE_MODELS = (
    ("sonnet", "Claude Sonnet (latest)"),
    ("opus", "Claude Opus (latest)"),
    ("haiku", "Claude Haiku (latest)"),
)
SCRUB_ENV = (
    "COPILOT_AGENT_SESSION_ID",
    "COPILOT_LOADER_PID",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_SOURCE_METADATA",
    "ANTIGRAVITY_AGENT",
    "ANTIGRAVITY_TRAJECTORY_ID",
    "ANTIGRAVITY_LS_VERSION",
    "ANTIGRAVITY_PROJECT_ID",
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SSE_PORT",
    "CODEX_THREAD_ID",
    "CODEX_SESSION_ID",
)


class AgentConflict(ValueError):
    pass


MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MODEL_TTL = 600
MODES = ("agent", "plan", "autopilot")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PERMISSIONS = ("allow-all", "ask")
SKILL_HINT = "instructions for the skill"

# How the hub handles each Copilot CLI slash command (reviewed against Copilot CLI 1.0.121's ACP
# `available_commands_update`). native = a hub control replaces it (`action` names the control);
# prompt = sent verbatim as the turn's prompt (ACP semantics; output arrives as the reply);
# unsupported = shown disabled with the reason. Unknown/new commands default to prompt.
_UNSUPPORTED_HOST = "Changes Copilot CLI configuration shared by every session on this machine; use a terminal."
COMMAND_SUPPORT = {
    "model": {"support": "native", "action": "model",
              "reason": "Use the model selector; it applies from the next turn."},
    "allow-all": {"support": "native", "action": "permission",
                  "reason": "Use the permission selector (allow-all or ask)."},
    "permissions": {"support": "native", "action": "permission",
                    "reason": "Use the permission selector (allow-all or ask)."},
    "autopilot": {"support": "native", "action": "mode",
                  "reason": "Use the mode selector (agent, plan, autopilot)."},
    "plan": {"support": "prompt", "action": "mode",
             "reason": "Sent as a planning request; switch the thread to plan mode with the mode selector."},
    "context": {"support": "prompt", "action": "context",
                "reason": "Runs Copilot's /context; the header meter shows the live usage."},
    "compact": {"support": "prompt"},
    "blame": {"support": "prompt"},
    "chronicle": {"support": "prompt"},
    "env": {"support": "prompt"},
    "fleet": {"support": "prompt"},
    "init": {"support": "prompt"},
    "list-dirs": {"support": "prompt"},
    "memory": {"support": "prompt"},
    "rename": {"support": "prompt", "reason": "Renames the Copilot session, not the hub thread title."},
    "research": {"support": "prompt"},
    "reset-allowed-tools": {"support": "prompt"},
    "review": {"support": "prompt"},
    "rubber-duck": {"support": "prompt"},
    "security-review": {"support": "prompt"},
    "session": {"support": "prompt"},
    "skills": {"support": "prompt"},
    "subconscious": {"support": "prompt"},
    "usage": {"support": "prompt"},
    "cwd": {"support": "unsupported",
            "reason": "The hub runs each thread in its project folder; changing it would not survive a host restart."},
    "add-dir": {"support": "unsupported",
                "reason": "Directory grants live in the Copilot process and are lost when the hub recycles it."},
    "every": {"support": "unsupported",
              "reason": "Copilot schedules die when the hub recycles an idle agent; use hub waits (schedule_wakeup)."},
    "after": {"support": "unsupported",
              "reason": "Copilot schedules die when the hub recycles an idle agent; use hub waits (schedule_wakeup)."},
    "index": {"support": "unsupported", "reason": "Interactive worktree index maintenance; run it in a terminal."},
    "mcp": {"support": "unsupported", "reason": _UNSUPPORTED_HOST},
    "plugin": {"support": "unsupported", "reason": _UNSUPPORTED_HOST},
    "sandbox": {"support": "unsupported", "reason": _UNSUPPORTED_HOST},
    "remote": {"support": "unsupported",
               "reason": "Remote control from GitHub web/mobile would compete with the hub for this session."},
    "share": {"support": "unsupported", "reason": "Publishing private hub threads to GitHub is disabled."},
}
HUB_COMMANDS = {
    "stop": {"description": "Stop the running turn", "hint": "", "support": "native", "action": "stop"},
    "new": {"description": "Start a new thread", "hint": "", "support": "native", "action": "new"},
}


def normalize_backend(value, default=""):
    """Validate and canonicalize a backend identifier (see BACKENDS)."""
    if value in (None, "", "default"):
        return default
    if isinstance(value, str):
        key = value.strip().lower()
        if key in BACKEND_ALIASES:
            return BACKEND_ALIASES[key]
    raise ValueError("Invalid agent backend. Choose " + ", ".join(f"'{key}'" for key in BACKENDS) + ".")


def detect_backend(executable="", configured=""):
    """Resolve the active backend from explicit config, environment, or executable name."""
    if configured not in (None, "", "default"):
        return normalize_backend(configured)
    env_backend = os.environ.get("HUB_AGENT_BACKEND", "").strip()
    if env_backend:
        return normalize_backend(env_backend)
    name = Path(str(executable or "")).name.lower()
    if name in ("agy", "antigravity") or name.startswith(("agy-", "fake-agy")) or "antigravity" in name:
        return "agy"
    if name.startswith(("claude", "fake-claude")):
        return "claude"
    if name.startswith(("codex", "fake-codex")):
        return "codex"
    return "copilot"


def default_executable(backend="copilot"):
    """Return the configured or standard CLI path for the given backend."""
    kind = normalize_backend(backend, "copilot")
    if kind == "copilot":
        return os.environ.get("HUB_COPILOT", str(Path.home() / ".local/bin/copilot"))
    return os.environ.get(BACKEND_ENV[kind]) or shutil.which(kind) or str(Path.home() / ".local/bin" / kind)


def _codex_models():
    """Models cached by the Codex CLI itself; empty means 'use the CLI's configured default'."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        listing = json.loads((home / "models_cache.json").read_text())
    except (OSError, ValueError):
        return []
    models = []
    for item in listing.get("models", []) if isinstance(listing, dict) else []:
        ident = item.get("slug") if isinstance(item, dict) else None
        if isinstance(ident, str) and MODEL_ID.match(ident) and item.get("visibility", "list") == "list":
            models.append({"id": ident, "name": str(item.get("display_name") or ident)[:80],
                           "cost": "", "default": False})
    return models


def clean_agent_env(base=None):
    """Strip parent agent session variables so child CLI invocations stay isolated."""
    env = dict(os.environ if base is None else base)
    for key in SCRUB_ENV:
        env.pop(key, None)
    return env


def _parse_acp_models(listing):
    models, seen = [], set()
    current = (listing or {}).get("currentModelId")
    for item in (listing or {}).get("availableModels", []):
        ident = item.get("modelId")
        meta = item.get("_meta") or {}
        if (not isinstance(ident, str) or not MODEL_ID.match(ident) or ident in seen
                or meta.get("copilotEnablement", "enabled") != "enabled"):
            continue
        seen.add(ident)
        models.append({
            "id": ident,
            "name": str(item.get("name") or ident)[:80],
            "cost": str(meta.get("copilotPriceCategory") or "").replace("_", " ")[:12],
            "default": ident == current,
        })
    return models


def _fetch_agy_cli_models(executable, timeout=15):
    """Fallback model parser for `agy models` plain-text output."""
    result = subprocess.run(
        [executable, "models"], stdin=subprocess.DEVNULL, capture_output=True,
        text=True, cwd=str(Path.home()), env=clean_agent_env(), timeout=timeout,
    )
    if result.returncode != 0:
        return []
    models, seen = [], set()
    for raw in ANSI_ESCAPE.sub("\n", result.stdout).splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("fetching"):
            continue
        parts = line.split(None, 1)
        ident = parts[0]
        if not MODEL_ID.match(ident) or ident in seen:
            continue
        seen.add(ident)
        name = parts[1].strip() if len(parts) > 1 and parts[1].strip() else ident
        models.append({"id": ident, "name": name[:80], "cost": "", "default": len(models) == 0})
    return models


def fetch_models(executable, timeout=30, backend=None):
    """Ask the configured agent CLI (ACP) which models this account can use."""
    kind = normalize_backend(backend) if backend else detect_backend(executable)
    label = BACKENDS[kind]
    if kind == "claude":
        return [{"id": ident, "name": name, "cost": "", "default": index == 0}
                for index, (ident, name) in enumerate(CLAUDE_MODELS)]
    if kind == "codex":
        return _codex_models()
    command = (
        [executable, "acp", "--stdio"]
        if kind == "agy"
        else [executable, "--acp", "--stdio", "--no-auto-update"]
    )
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd=str(Path.home()),
        env=clean_agent_env(), start_new_session=True,
    )
    timer = threading.Timer(timeout, process.kill)
    timer.start()
    try:
        for ident, method, params in (
            (1, "initialize", {"protocolVersion": 1, "clientCapabilities": {}}),
            (2, "session/new", {"cwd": str(Path.home()), "mcpServers": []}),
        ):
            process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params}) + "\n")
            process.stdin.flush()
        for line in process.stdout:
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            if reply.get("id") == 2:
                if "error" in reply:
                    break
                models = _parse_acp_models(reply.get("result", {}).get("models") or {})
                if models:
                    return models
                break
        if kind == "agy":
            models = _fetch_agy_cli_models(executable, timeout=min(timeout, 15))
            if models:
                return models
        raise RuntimeError(f"The {label} CLI did not return a model list.")
    finally:
        timer.cancel()
        try:
            process.kill()
        except ProcessLookupError:
            pass
        for stream in (process.stdin, process.stdout):
            if stream:
                stream.close()
        process.wait()


LOG_REMINDER = ("Research log reminder: this reply has neither a log-json entry nor a 'LOG: none' line. "
                "If this turn produced research knowledge (a method, change, experiment, finding or decision), ask the "
                "agent to document it in the Log tab per docs/RESEARCH_LOG_PROTOCOL.md.")
STATUS_LINE = re.compile(r"^\s*TASK_STATUS:\s*(DONE|NEEDS_INPUT|IN_PROGRESS)\s*$", re.M)


class AgentStore:
    def __init__(self, directory, backend=None):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.directory / "agents.sqlite3"
        self.key_path = self.directory / "operator.key"
        try:
            fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w") as stream:
                stream.write(secrets.token_urlsafe(48) + "\n")
        self.backend = detect_backend(os.environ.get("HUB_COPILOT", ""), backend)
        self.copilot_executable = default_executable("copilot")
        self.agy_executable = default_executable("agy")
        self.executable = (
            default_executable(self.backend)
            if self.backend != "copilot" and "HUB_COPILOT" not in os.environ
            else self.copilot_executable
        )
        self._models = (0.0, [])
        self._backend_models = {}
        self._models_lock = threading.Lock()
        self.key = self.key_path.read_text().strip()
        if len(self.key) < 32:
            raise RuntimeError("Invalid operator key; refusing to enable agent access.")
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS threads (
                    id INTEGER PRIMARY KEY, channel INTEGER NOT NULL, title TEXT NOT NULL,
                    session_id TEXT NOT NULL UNIQUE, closed INTEGER NOT NULL DEFAULT 0,
                    created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    role TEXT NOT NULL, text TEXT NOT NULL, created REAL NOT NULL,
                    nonce TEXT UNIQUE, job INTEGER);
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    message INTEGER NOT NULL UNIQUE REFERENCES messages(id),
                    status TEXT NOT NULL, created REAL NOT NULL, finished REAL,
                    error TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    job INTEGER NOT NULL REFERENCES jobs(id), kind TEXT NOT NULL,
                    text TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS task_links (
                    task INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    outcome TEXT NOT NULL DEFAULT 'working', applied INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS watches (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    kind TEXT NOT NULL, params TEXT NOT NULL, state_data TEXT NOT NULL DEFAULT '{}',
                    dedupe TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
                    state TEXT NOT NULL DEFAULT 'armed', finished REAL, outcome TEXT NOT NULL DEFAULT '');
                CREATE INDEX IF NOT EXISTS watches_state ON watches(state, thread);
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    command TEXT NOT NULL, pid INTEGER NOT NULL, log TEXT NOT NULL,
                    status_file TEXT NOT NULL, started REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS service (
                    id INTEGER PRIMARY KEY CHECK(id=1), heartbeat REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS messages_thread ON messages(thread, id);
                CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, id);
                CREATE INDEX IF NOT EXISTS events_thread ON events(thread, id);
            """)
            if not any(row["name"] == "token" for row in db.execute("PRAGMA table_info(jobs)")):
                db.execute("ALTER TABLE jobs ADD COLUMN token TEXT NOT NULL DEFAULT ''")
            if not any(row["name"] == "archived" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
            if not any(row["name"] == "project" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN project TEXT NOT NULL DEFAULT ''")
            if not any(row["name"] == "model" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN model TEXT NOT NULL DEFAULT ''")
            if not any(row["name"] == "role" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN role TEXT NOT NULL DEFAULT ''")
            if not any(row["name"] == "parent" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN parent INTEGER")
            if not any(row["name"] == "backend" for row in db.execute("PRAGMA table_info(threads)")):
                db.execute("ALTER TABLE threads ADD COLUMN backend TEXT NOT NULL DEFAULT ''")
            added = self._add_columns(db, "events", (
                ("call_id", "TEXT NOT NULL DEFAULT ''"), ("parent", "TEXT NOT NULL DEFAULT ''"),
                ("agent", "TEXT NOT NULL DEFAULT ''"), ("status", "TEXT NOT NULL DEFAULT ''"),
                ("data", "TEXT NOT NULL DEFAULT ''"), ("updated", "REAL")))
            if "updated" in added:
                db.execute("UPDATE events SET updated=created WHERE updated IS NULL")
            self._add_columns(db, "threads", (
                ("mode", "TEXT NOT NULL DEFAULT ''"), ("effort", "TEXT NOT NULL DEFAULT ''"),
                ("permission", "TEXT NOT NULL DEFAULT 'allow-all'"), ("context", "TEXT NOT NULL DEFAULT ''"),
                ("commands", "TEXT NOT NULL DEFAULT ''"), ("config", "TEXT NOT NULL DEFAULT ''"),
                # Adaptive workflow: the user's choice ('' = Auto) and the thread's routed state (JSON).
                ("workflow", "TEXT NOT NULL DEFAULT ''"), ("workflow_state", "TEXT NOT NULL DEFAULT ''")))
            self._add_columns(db, "jobs", (
                ("draft", "TEXT NOT NULL DEFAULT ''"), ("draft_at", "REAL"),
                ("resume", "INTEGER NOT NULL DEFAULT 0")))
            # Operator actions the agent has not been told about yet (e.g. a wait cancelled from the UI).
            self._add_columns(db, "watches", (("notice", "TEXT NOT NULL DEFAULT ''"),))
            db.executescript("""
                CREATE INDEX IF NOT EXISTS events_updated ON events(thread, updated);
                CREATE INDEX IF NOT EXISTS events_call ON events(job, kind, call_id) WHERE call_id<>'';
                CREATE TABLE IF NOT EXISTS approvals (
                    id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES threads(id),
                    job INTEGER NOT NULL REFERENCES jobs(id), call_id TEXT NOT NULL DEFAULT '',
                    type TEXT NOT NULL, request TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
                    answer TEXT NOT NULL DEFAULT '', created REAL NOT NULL, answered REAL);
                CREATE INDEX IF NOT EXISTS approvals_thread ON approvals(thread, state);
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL, updated REAL NOT NULL);
            """)
        os.chmod(self.path, 0o600)

    @staticmethod
    def _add_columns(db, table, columns):
        present = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        added = []
        for name, declaration in columns:
            if name not in present:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
                added.append(name)
        return added

    def executable_for(self, backend=None):
        kind = normalize_backend(backend, self.backend)
        if kind == self.backend:
            return self.executable
        if kind == "agy":
            return self.agy_executable
        return default_executable(kind)

    def label_for(self, job_or_backend=None):
        if isinstance(job_or_backend, dict):
            raw = job_or_backend.get("backend")
        else:
            raw = job_or_backend
        kind = normalize_backend(raw, self.backend)
        return BACKENDS[kind]

    def backends(self):
        return [
            {
                "id": kind,
                "name": BACKEND_TITLES[kind],
                "executable": self.executable_for(kind),
                "available": os.access(self.executable_for(kind), os.X_OK),
                "default": self.backend == kind,
            }
            for kind in BACKENDS
        ]

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10, factory=secret_redaction.RedactingConnection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def authenticate(self, key):
        return isinstance(key, str) and hmac.compare_digest(key.encode(), self.key.encode())

    def cookie(self):
        payload = f"{int(time.time() + 12 * 3600)}.{secrets.token_hex(16)}"
        signature = hmac.new(self.key.encode(), payload.encode(), hashlib.sha256).hexdigest()
        return payload + "." + signature

    def valid_cookie(self, value):
        try:
            payload, signature = value.rsplit(".", 1)
            expiry, _nonce = payload.split(".")
            expected = hmac.new(self.key.encode(), payload.encode(), hashlib.sha256).hexdigest()
            return int(expiry) > time.time() and hmac.compare_digest(signature, expected)
        except (ValueError, AttributeError):
            return False

    @staticmethod
    def string(body, key, limit):
        value = body.get(key) if isinstance(body, dict) else None
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{key} must contain 1 to {limit} characters.")
        return value.strip()

    @staticmethod
    def _thread(db, thread_id):
        row = db.execute("SELECT * FROM threads WHERE id=?", (thread_id,)).fetchone()
        if not row:
            raise ValueError("Thread not found.")
        return dict(row)

    @staticmethod
    def _stamp(db, thread):
        """A per-thread strictly increasing `updated` value so `since` cursors never skip a committed row."""
        # Stamp under the write lock: otherwise a concurrent writer can commit a later stamp first.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        latest = db.execute("SELECT max(updated) FROM events WHERE thread=?", (thread,)).fetchone()[0] or 0.0
        return max(time.time(), latest + 1e-6)

    @staticmethod
    def _event(db, job, kind, text):
        now = AgentStore._stamp(db, job["thread"])
        return db.execute(
            "INSERT INTO events(thread,job,kind,text,created,updated) VALUES(?,?,?,?,?,?)",
            (job["thread"], job["id"], kind, text, time.time(), now),
        ).lastrowid

    def _scrub(self, value):
        if isinstance(value, str):
            return value.replace(self.key, "[operator key redacted]")
        if isinstance(value, dict):
            return {key: self._scrub(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._scrub(item) for item in value]
        return value

    def record(self, job, kind, call_id, text=None, status=None, data=None, agent=None, parent=None, replace=False):
        """Insert or update the one structured event for (job, kind, call_id); `data` merges shallowly.

        Returns the event id. Every write bumps `updated`, which drives `since` deltas and the SSE stream.
        """
        call_id = str(call_id or "")[:200]
        if not call_id:
            raise ValueError("A call id is required for structured events.")
        with self.transaction() as db:
            row = db.execute("SELECT id,data FROM events WHERE job=? AND kind=? AND call_id=? ORDER BY id DESC LIMIT 1",
                             (job["id"], kind, call_id)).fetchone()
            merged = None
            if data is not None:
                previous = {}
                if row and row["data"] and not replace:
                    try:
                        previous = json.loads(row["data"])
                    except ValueError:
                        previous = {}
                merged = {**previous, **self._scrub(data)} if isinstance(previous, dict) else self._scrub(data)
                encoded = json.dumps(merged, ensure_ascii=False)
                if len(encoded) > 200000:
                    merged = {key: value for key, value in merged.items() if key not in ("input", "output", "diffs")}
                    merged["truncated"] = True
                    encoded = json.dumps(merged, ensure_ascii=False)
            now = self._stamp(db, job["thread"])
            if text is not None:
                text = self._scrub(str(text))[:16000]
            if row:
                sets, params = ["updated=?"], [now]
                for column, value in (("text", text), ("status", status), ("agent", agent), ("parent", parent)):
                    if value is not None:
                        sets.append(f"{column}=?")
                        params.append(str(value))
                if merged is not None:
                    sets.append("data=?")
                    params.append(encoded)
                db.execute(f"UPDATE events SET {','.join(sets)} WHERE id=?", (*params, row["id"]))
                return row["id"]
            return db.execute(
                "INSERT INTO events(thread,job,kind,text,created,call_id,parent,agent,status,data,updated) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (job["thread"], job["id"], kind, text or "", time.time(), call_id, str(parent or ""),
                 str(agent or ""), str(status or ""), encoded if merged is not None else "", now),
            ).lastrowid

    def has_call(self, thread_id, kind, call_id):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM events WHERE thread=? AND kind=? AND call_id=? LIMIT 1",
                              (thread_id, kind, call_id)).fetchone() is not None

    def set_draft(self, job, text):
        with self.connect() as db:
            db.execute("UPDATE jobs SET draft=?,draft_at=? WHERE id=? AND status IN ('running','cancelling')",
                       (self._scrub(text or "")[-64000:], time.time(), job["id"]))

    def set_job_token(self, job, token):
        """Point the running job at the token baked into a long-lived ACP host's environment."""
        with self.connect() as db:
            db.execute("UPDATE jobs SET token=? WHERE id=?", (token, job["id"]))
        job["token"] = token

    def set_snapshot(self, thread_id, **fields):
        """Store runtime snapshots (context, commands, config) for a thread as JSON."""
        allowed = {"context", "commands", "config"}
        values = {key: json.dumps(value, ensure_ascii=False) if value is not None else ""
                  for key, value in fields.items() if key in allowed}
        if not values:
            return
        with self.connect() as db:
            db.execute(f"UPDATE threads SET {','.join(f'{key}=?' for key in values)} WHERE id=?",
                       (*values.values(), thread_id))

    def set_cache(self, key, value):
        with self.connect() as db:
            db.execute("INSERT INTO cache(key,value,updated) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
                       "value=excluded.value,updated=excluded.updated", (key, json.dumps(value), time.time()))

    def get_cache(self, key, default=None):
        with self.connect() as db:
            row = db.execute("SELECT value FROM cache WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except ValueError:
            return default

    def notify(self, thread_id, title, message="", level="info"):
        """Post a `notify` event (toast + browser notification) on the thread's latest job."""
        if level not in ("info", "success", "warning", "error"):
            level = "info"
        title = str(title or "").strip()[:200]
        if not title:
            raise ValueError("A notification title is required.")
        with self.connect() as db:
            job = db.execute("SELECT id FROM jobs WHERE thread=? ORDER BY id DESC LIMIT 1", (thread_id,)).fetchone()
        if not job:
            raise ValueError("This thread has no turn to attach a notification to.")
        payload = {"title": title, "message": str(message or "")[:4000], "level": level}
        return self.record({"thread": thread_id, "id": job["id"]}, "notify", "notify:" + uuid.uuid4().hex[:12],
                           text=json.dumps(payload, ensure_ascii=False), status=level, data=payload)

    # -- approvals ---------------------------------------------------------------------------------
    @staticmethod
    def _approval_view(row):
        view = dict(row)
        for key in ("request", "answer"):
            try:
                view[key] = json.loads(view[key]) if view[key] else None
            except ValueError:
                view[key] = None
        return view

    def create_approval(self, job, kind, call_id, request):
        if kind not in ("permission", "question"):
            raise ValueError("Unknown approval type.")
        with self.connect() as db:
            number = db.execute(
                "INSERT INTO approvals(thread,job,call_id,type,request,created) VALUES(?,?,?,?,?,?)",
                (job["thread"], job["id"], str(call_id or "")[:200], kind,
                 json.dumps(self._scrub(request), ensure_ascii=False), time.time())).lastrowid
            return self._approval_view(db.execute("SELECT * FROM approvals WHERE id=?", (number,)).fetchone())

    def approval(self, approval_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        return self._approval_view(row) if row else None

    def pending_approvals(self, thread_id, db=None):
        if db is None:
            with self.connect() as db:
                return self.pending_approvals(thread_id, db)
        return [self._approval_view(row) for row in db.execute(
            "SELECT * FROM approvals WHERE thread=? AND state='pending' ORDER BY id", (thread_id,))]

    def settle_approval(self, approval_id, state, answer=None):
        """Close a pending approval (worker side: expiry/cancel). Returns True when it was still pending."""
        with self.connect() as db:
            return db.execute(
                "UPDATE approvals SET state=?,answer=?,answered=? WHERE id=? AND state='pending'",
                (state, json.dumps(answer) if answer is not None else "", time.time(), approval_id)).rowcount == 1

    @staticmethod
    def _check_answer(schema, answer):
        if not isinstance(answer, dict):
            raise ValueError("answer must be an object.")
        schema = schema if isinstance(schema, dict) else {}
        properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for name in schema.get("required") if isinstance(schema.get("required"), list) else []:
            if answer.get(name) in (None, ""):
                raise ValueError(f"'{name}' is required.")
        types = {"string": str, "boolean": bool, "integer": int, "number": (int, float)}
        for name, value in answer.items():
            spec = properties.get(name)
            if not isinstance(spec, dict):
                raise ValueError(f"Unknown field '{name}'.")
            expected = types.get(spec.get("type"))
            if expected and (not isinstance(value, expected) or
                             (spec.get("type") in ("integer", "number") and isinstance(value, bool))):
                raise ValueError(f"'{name}' must be a {spec.get('type')}.")
            choices = spec.get("enum") or [item.get("const") for item in spec.get("oneOf") or []
                                           if isinstance(item, dict) and "const" in item]
            if choices and value not in choices:
                raise ValueError(f"'{name}' must be one of the offered choices.")
            if isinstance(value, str) and len(value) > 20000:
                raise ValueError(f"'{name}' is too long.")

    def answer_approval(self, thread_id, approval_id, body):
        """Operator decision from the API: {option_id} | {answer:{...}} | {decline:true} | {cancel:true}."""
        if not isinstance(body, dict):
            raise ValueError("Expected a JSON object.")
        with self.transaction() as db:
            row = db.execute("SELECT * FROM approvals WHERE id=? AND thread=?", (approval_id, thread_id)).fetchone()
            if not row:
                raise ValueError("Approval not found.")
            approval = self._approval_view(row)
            if approval["state"] != "pending":
                raise AgentConflict("This request was already answered or has expired.")
            request = approval["request"] or {}
            if body.get("cancel") is True:
                answer = {"action": "cancel"}
            elif approval["type"] == "permission":
                option = body.get("option_id")
                offered = [item.get("optionId") for item in request.get("options") or [] if isinstance(item, dict)]
                if not isinstance(option, str) or option not in offered:
                    raise ValueError("option_id must be one of the offered options.")
                answer = {"option_id": option}
            elif body.get("decline") is True:
                answer = {"action": "decline"}
            else:
                self._check_answer(request.get("requestedSchema") or {}, body.get("answer"))
                answer = {"action": "accept", "content": body["answer"]}
            db.execute("UPDATE approvals SET state='answered',answer=?,answered=? WHERE id=?",
                       (json.dumps(answer, ensure_ascii=False), time.time(), approval_id))
            return self._approval_view(db.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone())

    @staticmethod
    def _cancel(db, where, params, reason):
        jobs = db.execute(
            f"SELECT * FROM jobs WHERE {where} AND status IN ('queued','running')", params
        ).fetchall()
        for job in jobs:
            status = "cancelling" if job["status"] == "running" else "cancelled"
            db.execute("UPDATE jobs SET status=?,error=? WHERE id=?", (status, reason, job["id"]))
            AgentStore._event(db, job, "status", reason)

    def set_enabled(self, channel, enabled):
        if type(enabled) is not bool:
            raise ValueError("enabled must be true or false.")
        with self.transaction() as db:
            db.execute(
                "INSERT INTO channels(id,enabled) VALUES(?,?) "
                "ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled", (channel, enabled),
            )
            if not enabled:
                self._cancel(db, "thread IN (SELECT id FROM threads WHERE channel=?)",
                             (channel,), "AI disabled. Pending requests cancelled; running work is stopping.")
        return {"enabled": enabled}

    def reconcile_channels(self, ids):
        with self.connect() as db:
            stale = [row["id"] for row in db.execute("SELECT id FROM channels WHERE enabled=1")
                     if row["id"] not in ids]
        for channel in stale:
            self.set_enabled(channel, False)

    @staticmethod
    def _indicator(db, thread):
        if thread["closed"] or thread["archived"]:
            return ""
        status, outcome = thread["status"], thread["outcome"]
        if status in ("queued", "running", "cancelling"):
            return "working"
        if status in ("failed", "cancelled") or outcome in ("failed", "stopped"):
            return "error"
        if status != "done":
            return ""
        if db.execute("SELECT 1 FROM watches WHERE thread=? AND state='armed'", (thread["id"],)).fetchone():
            return "waiting"
        reply = db.execute(
            "SELECT text FROM messages WHERE thread=? AND role='assistant' ORDER BY id DESC LIMIT 1",
            (thread["id"],)).fetchone()
        text = reply["text"] if reply else ""
        declared = STATUS_LINE.findall(text)[-1:]
        if declared == ["DONE"]:
            return "done"
        if declared == ["IN_PROGRESS"]:
            return "working"
        if declared == ["NEEDS_INPUT"] or outcome == "needs_input":
            return "waiting"
        if outcome == "working" and not text:
            return "working"
        lines = [line for line in text.splitlines() if line.strip()]
        if lines and lines[-1].rstrip().endswith("?"):
            return "waiting"
        return "done"

    def indicators(self):
        """Per-channel list of thread indicators with the latest job id, for the sidebar and Chat badge."""
        result = {}
        with self.connect() as db:
            for row in self._threads(db):
                kind = self._indicator(db, row)
                if kind:
                    job = db.execute("SELECT max(id) FROM jobs WHERE thread=?", (row["id"],)).fetchone()[0]
                    result.setdefault(row["channel"], []).append({"thread": row["id"], "kind": kind, "job": job})
        return result

    @staticmethod
    def _threads(db, channel=None):
        where, params = ("WHERE channel=?", (channel,)) if channel is not None else ("", ())
        return db.execute(f"""
            SELECT t.*, COALESCE((SELECT status FROM jobs WHERE thread=t.id
                ORDER BY id DESC LIMIT 1), 'idle') AS status,
                (SELECT outcome FROM task_links WHERE thread=t.id) AS outcome
            FROM threads t {where} ORDER BY id DESC
        """, params).fetchall()

    def channel(self, channel):
        with self.connect() as db:
            row = db.execute("SELECT enabled FROM channels WHERE id=?", (channel,)).fetchone()
            threads = self._threads(db, channel)
            beat = db.execute("SELECT heartbeat FROM service WHERE id=1").fetchone()
            return {
                "enabled": bool(row and row["enabled"]),
                "online": bool(beat and time.time() - beat["heartbeat"] < 15),
                "threads": [{**dict(row), "indicator": self._indicator(db, row)} for row in threads],
            }

    def models(self, backend=None):
        kind = normalize_backend(backend, self.backend)
        with self._models_lock:
            if kind == self.backend:
                fetched, models = self._models
            else:
                fetched, models = self._backend_models.get(kind, (0.0, []))
            if models and time.time() - fetched < MODEL_TTL:
                return models
            try:
                if kind == self.backend:
                    models = fetch_models(self.executable, backend=kind)
                else:
                    models = fetch_models(self.executable_for(kind), backend=kind)
            except (OSError, RuntimeError, ValueError) as error:
                if models:
                    return models
                raise AgentConflict("Could not fetch the model list: " + str(error)) from error
            now = time.time()
            if kind == self.backend:
                self._models = (now, models)
            else:
                self._backend_models[kind] = (now, models)
            return models

    def _stored_backend(self, backend):
        resolved = normalize_backend(backend, "")
        if resolved:
            return resolved
        return self.backend if self.backend != "copilot" else ""

    def create_thread(self, channel, body, project=""):
        title = self.string(body, "title", 120)
        raw_backend = body.get("backend") if isinstance(body, dict) else None
        backend = self._stored_backend(raw_backend)
        model = body.get("model") if isinstance(body, dict) else None
        if model in (None, "", "default"):
            model = ""
        elif not isinstance(model, str) or not MODEL_ID.match(model):
            raise ValueError("Invalid model.")
        elif model not in {item["id"] for item in self.models(backend or None)}:
            raise ValueError("That model is not available.")
        with self.transaction() as db:
            if db.execute("SELECT count(*) FROM threads WHERE channel=?", (channel,)).fetchone()[0] >= 500:
                raise ValueError("This channel has reached its 500-thread limit.")
            cursor = db.execute(
                "INSERT INTO threads(channel,title,session_id,created,model,project,backend) VALUES(?,?,?,?,?,?,?)",
                (channel, title, str(uuid.uuid4()), time.time(), model, project, backend),
            )
            return self.thread_view(self._thread(db, cursor.lastrowid))

    def attach_agent(self, thread_id, project, role="", backend=""):
        """Tag an existing thread with a project; optionally make it the project's Astra."""
        resolved_backend = normalize_backend(backend, "")
        with self.transaction() as db:
            self._thread(db, thread_id)
            db.execute(
                "UPDATE threads SET project=?, role=CASE WHEN ?<>'' THEN ? ELSE role END, "
                "backend=CASE WHEN ?<>'' THEN ? ELSE backend END WHERE id=?",
                (project, role, role, resolved_backend, resolved_backend, thread_id),
            )
            return self._thread(db, thread_id)

    def ensure_astra(self, channel, project, name, backend=""):
        """Return the project's Astra thread, creating it once."""
        resolved_backend = self._stored_backend(backend)
        with self.transaction() as db:
            row = db.execute("SELECT id FROM threads WHERE project=? AND role='astra' ORDER BY id LIMIT 1",
                             (project,)).fetchone()
            if row:
                return {**self._thread(db, row["id"]), "created": False}
            cursor = db.execute(
                "INSERT INTO threads(channel,title,session_id,created,project,role,backend) VALUES(?,?,?,?,?,'astra',?)",
                (channel, f"Astra: {name}"[:120], str(uuid.uuid4()), time.time(), project, resolved_backend))
            return {**self._thread(db, cursor.lastrowid), "created": True}

    def create_astra(self, channel, project, name, backend=""):
        resolved_backend = self._stored_backend(backend)
        with self.transaction() as db:
            cursor = db.execute(
                "INSERT INTO threads(channel,title,session_id,created,project,role,backend) VALUES(?,?,?,?,?,'astra',?)",
                (channel, f"Astra: {name}"[:120], str(uuid.uuid4()), time.time(), project, resolved_backend))
            return self._thread(db, cursor.lastrowid)

    def spawn_from_report(self, db, job, response):
        """Create worker threads from an Astra spawn-json block; workers cannot spawn."""
        thread = self._thread(db, job["thread"])
        match = SPAWN_BLOCK.search(response)
        if not match or thread["role"] not in ("astra", "worker"):
            return 0
        try:
            data = json.loads(match.group(1))
        except ValueError:
            return 0
        agents = data.get("agents") if isinstance(data, dict) else None
        root = thread
        while root["parent"]:
            root = self._thread(db, root["parent"])
        total = len(self._descendants(db, root["id"]))
        count = 0
        for agent in (agents if isinstance(agents, list) else [])[:MAX_SPAWN_PER_TURN]:
            if not isinstance(agent, dict) or not str(agent.get("brief", "")).strip():
                continue
            if total + count >= MAX_CHILDREN:
                break
            title = str(agent.get("title") or agent.get("role") or "Worker")[:100]
            try:
                child_backend = normalize_backend(agent.get("backend"), thread.get("backend", ""))
            except ValueError:
                child_backend = thread.get("backend", "")
            child = db.execute(
                "INSERT INTO threads(channel,title,session_id,created,project,role,parent,backend) VALUES(?,?,?,?,?,'worker',?,?)",
                (thread["channel"], title, str(uuid.uuid4()), time.time(), thread["project"], thread["id"], child_backend)).lastrowid
            message = db.execute(
                "INSERT INTO messages(thread,role,text,created,nonce) VALUES(?,'user',?,?,?)",
                (child, str(agent["brief"]).strip()[:12000], time.time(), str(uuid.uuid4()))).lastrowid
            queued = db.execute("INSERT INTO jobs(thread,message,status,created) VALUES(?,?,'queued',?)",
                                (child, message, time.time())).lastrowid
            db.execute("UPDATE messages SET job=? WHERE id=?", (queued, message))
            count += 1
        return count

    @staticmethod
    def _event_view(row):
        view = dict(row)
        raw = view.get("data")
        try:
            view["data"] = json.loads(raw) if raw else None
        except ValueError:
            view["data"] = None
        for key in ("call_id", "parent", "agent", "status"):
            view[key] = view.get(key) or ""
        view["updated"] = view.get("updated") or view.get("created")
        return view

    @staticmethod
    def thread_view(row):
        view = dict(row)
        for key in ("context", "config"):
            try:
                view[key] = json.loads(view[key]) if view.get(key) else None
            except ValueError:
                view[key] = None
        try:
            view["commands"] = json.loads(view["commands"]) if view.get("commands") else []
        except ValueError:
            view["commands"] = []
        view.setdefault("permission", "allow-all")
        view["workflow_state"] = workflow_hub.load_state(view.get("workflow_state"))
        view["workflow_router"] = workflow_hub.flag()
        return view

    @staticmethod
    def _live(db, thread_id):
        row = db.execute("SELECT id,draft,draft_at FROM jobs WHERE thread=? AND status IN ('running','cancelling') "
                         "ORDER BY id DESC LIMIT 1", (thread_id,)).fetchone()
        if not row or not row["draft"]:
            return None
        return {"job": row["id"], "text": row["draft"], "at": row["draft_at"]}

    @staticmethod
    def _cursor(db, thread_id):
        return db.execute("SELECT coalesce(max(updated),0) FROM events WHERE thread=?", (thread_id,)).fetchone()[0]

    def changed_events(self, db, thread_id, since, limit=500):
        """Rows updated after `since` (oldest changes first, returned in id order) and the exact next cursor.

        `updated` is strictly increasing per thread, so the cursor never skips a row even when `limit` truncates.
        """
        rows = [self._event_view(row) for row in db.execute(
            "SELECT * FROM events WHERE thread=? AND updated>? ORDER BY updated LIMIT ?", (thread_id, since, limit))]
        cursor = max([since] + [row["updated"] or 0 for row in rows])
        return sorted(rows, key=lambda row: row["id"]), cursor

    def thread(self, thread_id, before=None, since=None):
        with self.connect() as db:
            thread = self._thread(db, thread_id)
            messages = db.execute("SELECT * FROM messages WHERE thread=? ORDER BY id", (thread_id,))
            cursor = self._cursor(db, thread_id)
            if since is not None:
                (shown, cursor), older = self.changed_events(db, thread_id, since), False
            else:
                bound = before or 2**63 - 1
                events = list(db.execute(
                    "SELECT * FROM events WHERE thread=? AND id<? ORDER BY id DESC LIMIT 201",
                    (thread_id, bound),
                ))
                shown = [self._event_view(row) for row in reversed(events[:200])]
                older = len(events) > 200
            return {
                "thread": self.thread_view(thread), "messages": [dict(row) for row in messages],
                "events": shown,
                "has_older_events": older,
                **self.watch_overview(db, thread_id),
                "jobs": [{key: value for key, value in dict(row).items() if key != "draft"} for row in db.execute(
                    "SELECT * FROM jobs WHERE thread=? ORDER BY id", (thread_id,)
                )],
                "cursor": cursor,
                "live": self._live(db, thread_id),
                "approvals": self.pending_approvals(thread_id, db),
            }

    def stream_state(self, thread_id, since, last_message):
        """One cheap poll for the SSE stream: changed events plus the small state needed to detect changes."""
        with self.connect() as db:
            thread = self._thread(db, thread_id)
            events, cursor = self.changed_events(db, thread_id, since)
            return {
                "thread": self.thread_view(thread),
                "cursor": cursor,
                "events": events,
                "messages": [dict(row) for row in db.execute(
                    "SELECT * FROM messages WHERE thread=? AND id>? ORDER BY id", (thread_id, last_message))],
                "jobs": [dict(row) for row in db.execute(
                    "SELECT id,thread,message,status,created,finished,error,resume FROM jobs WHERE thread=? ORDER BY id",
                    (thread_id,))],
                "live": self._live(db, thread_id),
                "approvals": self.pending_approvals(thread_id, db),
            }

    def overview(self, thread_id):
        with self.connect() as db:
            self._thread(db, thread_id)
            return self.watch_overview(db, thread_id)

    # -- settings and commands ---------------------------------------------------------------------
    def _config_values(self, thread, option_id):
        config = self.thread_view(thread).get("config") or {}
        for option in config.get("options") or []:
            if isinstance(option, dict) and option.get("id") == option_id:
                return [str(item.get("value")) for item in option.get("options") or []
                        if isinstance(item, dict) and item.get("value") is not None]
        return None

    def update_settings(self, thread_id, body):
        """Validate and store per-thread runtime settings; they apply at the start of the next turn."""
        with self.connect() as db:
            thread = self._thread(db, thread_id)
        changes = {}
        if "model" in body:
            model = body["model"]
            if model in (None, "", "default"):
                model = ""
            elif not isinstance(model, str) or not MODEL_ID.match(model):
                raise ValueError("Invalid model.")
            else:
                offered = self._config_values(thread, "model")
                if offered is None:
                    offered = [item["id"] for item in self.models(thread.get("backend") or None)]
                if model not in offered:
                    raise ValueError("That model is not available.")
            changes["model"] = model
        if "mode" in body:
            mode = body["mode"] or ""
            if mode not in ("", *MODES):
                raise ValueError("mode must be one of agent, plan or autopilot.")
            offered = self._config_values(thread, "mode")
            if mode and offered is not None and not any(value == mode or value.endswith("#" + mode)
                                                        for value in offered):
                raise ValueError("That mode is not offered by this agent.")
            changes["mode"] = mode
        if "effort" in body:
            effort = body["effort"] or ""
            offered = self._config_values(thread, "reasoning_effort") or list(EFFORTS)
            if effort and (not isinstance(effort, str) or effort not in offered):
                raise ValueError("effort must be one of " + ", ".join(offered) + ".")
            changes["effort"] = effort
        if "workflow" in body:
            choice = body["workflow"] or ""
            choice = "" if choice == "auto" else choice
            if choice not in workflow_hub.CHOICES:
                raise ValueError("workflow must be one of auto, " + ", ".join(c for c in workflow_hub.CHOICES if c) + ".")
            changes["workflow"] = choice
        if "permission" in body:
            if body["permission"] not in PERMISSIONS:
                raise ValueError("permission must be 'allow-all' or 'ask'.")
            changes["permission"] = body["permission"]
        if changes:
            with self.connect() as db:
                db.execute(f"UPDATE threads SET {','.join(f'{key}=?' for key in changes)} WHERE id=?",
                           (*changes.values(), thread_id))
        with self.connect() as db:
            return self.thread_view(self._thread(db, thread_id))

    def commands(self, thread_id):
        """Slash commands for a thread: runtime snapshot (or the backend's last global one) + hub commands."""
        with self.connect() as db:
            thread = self.thread_view(self._thread(db, thread_id))
        backend = normalize_backend(thread.get("backend"), self.backend)
        listing = thread["commands"] or self.get_cache(f"commands:{backend}", []) or []
        result, seen = [], set()
        for item in listing:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            name = item["name"].strip().lstrip("/")
            if not name or name in seen:
                continue
            seen.add(name)
            hint = str(item.get("hint") or "")
            source = "skill" if hint == SKILL_HINT else "runtime"
            entry = {"name": name, "description": str(item.get("description") or "")[:600], "hint": hint,
                     "source": source}
            entry.update(COMMAND_SUPPORT.get(name, {"support": "prompt"}) if source == "runtime"
                         else {"support": "prompt"})
            result.append(entry)
        project_dir = hub_projects.project_directory(thread.get("project") or "") or None
        for entry in workflow_hub.project_commands(project_dir):
            if entry["name"] not in seen:
                seen.add(entry["name"])
                result.append(entry)
        for name, spec in HUB_COMMANDS.items():
            if name not in seen:
                result.append({"name": name, "source": "hub", **spec})
        return {"commands": result, "backend": backend}

    def set_closed(self, thread_id, closed):
        if type(closed) is not bool:
            raise ValueError("closed must be true or false.")
        with self.transaction() as db:
            self._thread(db, thread_id)
            db.execute("UPDATE threads SET closed=? WHERE id=?", (closed, thread_id))
            if closed:
                self._cancel(db, "thread=?", (thread_id,), "Thread closed. Stopping pending work.")
        return {"closed": closed}

    @staticmethod
    def _descendants(db, thread_id):
        return [row[0] for row in db.execute(
            "WITH RECURSIVE d(id) AS (SELECT id FROM threads WHERE parent=? "
            "UNION SELECT t.id FROM threads t JOIN d ON t.parent=d.id) SELECT id FROM d", (thread_id,))]

    def set_archived(self, thread_id, archived):
        if type(archived) is not bool:
            raise ValueError("archived must be true or false.")
        with self.transaction() as db:
            self._thread(db, thread_id)
            ids = [thread_id] + self._descendants(db, thread_id)
            marks = ",".join("?" * len(ids))
            db.execute(f"UPDATE threads SET archived=? WHERE id IN ({marks})", (archived, *ids))
            if archived:
                self._cancel(db, f"thread IN ({marks})", tuple(ids), "Thread archived. Stopping pending work.")
        return {"archived": archived}

    def interrupt(self, thread_id, body):
        """Stop the running turn and queue this message to run next (it survives the interruption)."""
        return self.submit(thread_id, body, interrupt=True)

    def submit(self, thread_id, body, interrupt=False):
        nonce = self.string(body, "nonce", 100)
        attachment = body.get("attachment") if isinstance(body, dict) else None
        if attachment is not None:
            if not isinstance(attachment, str) or not attachment.strip() or len(attachment) > ATTACHMENT_LIMIT:
                raise ValueError(f"attachment must contain 1 to {ATTACHMENT_LIMIT} characters.")
            note = body.get("text") if isinstance(body.get("text"), str) else ""
            digest = hashlib.sha256(nonce.encode()).hexdigest()[:24]
            path = self.directory / "attachments" / f"{int(thread_id)}-{digest}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(secret_redaction.redact(attachment), encoding="utf-8")
            content = f"[[attachment:pasted-text.md|{len(attachment)}|{path}]]\nThe user's message was too long to send inline and was saved as the Markdown file above. Read that file in full and treat its contents as the user's message."
            if note.strip():
                content += f"\n\n{note.strip()[:2000]}"
        else:
            content = self.string(body, "text", 100000)
        with self.transaction() as db:
            previous = db.execute("SELECT * FROM messages WHERE nonce=?", (nonce,)).fetchone()
            if previous:
                if previous["thread"] != thread_id or previous["text"] != secret_redaction.redact(content):
                    raise AgentConflict("This request ID was already used for a different message.")
                return dict(previous)
            thread = self._thread(db, thread_id)
            channel = db.execute("SELECT enabled FROM channels WHERE id=?", (thread["channel"],)).fetchone()
            if thread["closed"] or thread["archived"] or not channel or not channel["enabled"]:
                raise AgentConflict("Enable AI and reopen this thread before sending.")
            if db.execute("SELECT count(*) FROM messages WHERE thread=?", (thread_id,)).fetchone()[0] >= 1000:
                raise ValueError("This thread is full. Start a new thread.")
            if interrupt:
                self._cancel(db, "thread=?", (thread_id,),
                             "Interrupted by a new message. Changes already made are not undone.")
            cursor = db.execute(
                "INSERT INTO messages(thread,role,text,created,nonce) VALUES(?,?,?,?,?)",
                (thread_id, "user", content, time.time(), nonce),
            )
            message_id = cursor.lastrowid
            job = db.execute(
                "INSERT INTO jobs(thread,message,status,created,resume) VALUES(?,?,'queued',?,?)",
                (thread_id, message_id, time.time(), int(bool(interrupt))),
            ).lastrowid
            db.execute("UPDATE messages SET job=? WHERE id=?", (job, message_id))
            return dict(db.execute("SELECT * FROM messages WHERE id=?", (message_id,)).fetchone())

    def start_task(self, task, channel, title, text, project="", backend=""):
        """Open (or reuse) the one dedicated thread for a task and queue its first request."""
        resolved_backend = self._stored_backend(backend)
        with self.transaction() as db:
            enabled = db.execute("SELECT enabled FROM channels WHERE id=?", (channel,)).fetchone()
            if not enabled or not enabled["enabled"]:
                raise AgentConflict("Turn on AI in this channel's Agent chat first.")
            link = db.execute("SELECT * FROM task_links WHERE task=?", (task,)).fetchone()
            if link:
                thread = self._thread(db, link["thread"])
                active = db.execute(
                    "SELECT 1 FROM jobs WHERE thread=? AND status IN ('queued','running','cancelling')",
                    (thread["id"],)).fetchone()
                if active or (not thread["closed"] and link["outcome"] == "needs_input"):
                    return {"thread": thread["id"], "channel": thread["channel"], "reused": True}
            if db.execute("SELECT count(*) FROM threads WHERE channel=?", (channel,)).fetchone()[0] >= 500:
                raise ValueError("This channel has reached its 500-thread limit.")
            thread_id = db.execute(
                "INSERT INTO threads(channel,title,session_id,created,project,backend) VALUES(?,?,?,?,?,?)",
                (channel, title[:120], str(uuid.uuid4()), time.time(), project, resolved_backend),
            ).lastrowid
            message = db.execute(
                "INSERT INTO messages(thread,role,text,created,nonce) VALUES(?,'user',?,?,?)",
                (thread_id, text[:100000], time.time(), str(uuid.uuid4())),
            ).lastrowid
            job = db.execute(
                "INSERT INTO jobs(thread,message,status,created) VALUES(?,?,'queued',?)",
                (thread_id, message, time.time()),
            ).lastrowid
            db.execute("UPDATE messages SET job=? WHERE id=?", (job, message))
            db.execute(
                "INSERT INTO task_links(task,thread,outcome,applied) VALUES(?,?,'working',0) "
                "ON CONFLICT(task) DO UPDATE SET thread=excluded.thread,outcome='working',applied=0",
                (task, thread_id),
            )
            return {"thread": thread_id, "channel": channel, "reused": False}

    def task_states(self):
        with self.connect() as db:
            rows = db.execute("""
                SELECT l.task, l.thread, l.outcome, l.applied, t.channel, t.closed, t.session_id,
                    EXISTS (SELECT 1 FROM jobs j WHERE j.thread=l.thread
                        AND j.status IN ('queued','running','cancelling')) AS active,
                    EXISTS (SELECT 1 FROM watches w WHERE w.thread=l.thread AND w.state='armed') AS watching
                FROM task_links l JOIN threads t ON t.id=l.thread
            """).fetchall()
            return {
                row["task"]: {
                    "thread": row["thread"], "channel": row["channel"], "agent": row["session_id"][:8],
                    "state": "working" if row["active"] else "waiting" if row["watching"] else row["outcome"],
                    "pending": row["outcome"] == "done" and not row["applied"],
                } for row in rows
            }

    def archive_for_task(self, task, archived):
        """Mirror a task's crossed-out state onto its dedicated chat thread."""
        with self.transaction() as db:
            link = db.execute("SELECT thread FROM task_links WHERE task=?", (task,)).fetchone()
            if link:
                db.execute("UPDATE threads SET archived=? WHERE id=?", (archived, link["thread"]))
                if archived:
                    self._cancel(db, "thread=?", (link["thread"],), "Task completed. Stopping pending work.")

    def last_reply(self, thread):
        with self.connect() as db:
            row = db.execute(
                "SELECT text FROM messages WHERE thread=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                (thread,)).fetchone()
            return row["text"] if row else ""

    def log_reports(self, after, limit=50):
        """Assistant replies newer than message id `after` that carry a log-json block, plus the newest id."""
        with self.connect() as db:
            newest = db.execute("SELECT coalesce(max(id), 0) FROM messages").fetchone()[0]
            rows = db.execute("""
                SELECT m.id, m.thread, m.text, t.project, t.session_id, t.channel FROM messages m JOIN threads t ON t.id=m.thread
                WHERE m.id>? AND m.role='assistant' AND m.text LIKE '%```log-json%' ORDER BY m.id LIMIT ?
            """, (after, limit)).fetchall()
            return [dict(row) for row in rows], newest

    def note(self, thread, text):
        """Post a hub status line into a thread's activity."""
        with self.connect() as db:
            self._watch_event(db, thread, text)

    def mark_applied(self, task):
        with self.connect() as db:
            db.execute("UPDATE task_links SET applied=1 WHERE task=? AND outcome='done'", (task,))

    def hosting_channel(self, valid, preferred=()):
        """First AI-enabled channel, trying the project's own channels before any other."""
        with self.connect() as db:
            enabled = [row["id"] for row in db.execute("SELECT id FROM channels WHERE enabled=1 ORDER BY id")
                       if row["id"] in valid]
        return next((c for c in enabled if c in preferred), enabled[0] if enabled else None)

    def claim(self):
        with self.transaction() as db:
            job = db.execute("""
                SELECT j.*, t.session_id, t.title, t.channel, t.model, t.project, t.role, t.backend,
                    t.mode, t.effort, t.permission, t.workflow, t.workflow_state, m.text
                FROM jobs j JOIN threads t ON t.id=j.thread
                JOIN channels c ON c.id=t.channel JOIN messages m ON m.id=j.message
                WHERE j.status='queued' AND c.enabled=1 AND t.closed=0 AND t.archived=0
                AND NOT EXISTS (SELECT 1 FROM jobs active WHERE active.thread=j.thread
                    AND active.status IN ('running','cancelling'))
                ORDER BY j.id LIMIT 1
            """).fetchone()
            if not job:
                return None
            job = dict(job)
            job["token"] = secrets.token_urlsafe(24)
            notices = db.execute("SELECT id,notice FROM watches WHERE thread=? AND notice<>'' ORDER BY id",
                                 (job["thread"],)).fetchall()
            job["notices"] = [{"watch": row["id"], "text": row["notice"]} for row in notices]
            db.execute("UPDATE jobs SET status='running',token=? WHERE id=?", (job["token"], job["id"]))
            label = self.label_for(job)
            self._event(db, job, "status", f"Matched to {label} session " + job["session_id"])
            return job

    def bind_session(self, job, session_id):
        """Bind a CLI-allocated conversation ID on the first turn of a thread."""
        if not isinstance(session_id, str) or not MODEL_ID.match(session_id) or session_id == job.get("session_id"):
            return
        with self.transaction() as db:
            prior = db.execute(
                "SELECT 1 FROM jobs WHERE thread=? AND id<>? AND status='done' LIMIT 1",
                (job["thread"], job["id"]),
            ).fetchone()
            taken = db.execute(
                "SELECT 1 FROM threads WHERE session_id=? AND id<>? LIMIT 1",
                (session_id, job["thread"]),
            ).fetchone()
            if prior or taken:
                return
            db.execute("UPDATE threads SET session_id=? WHERE id=?", (session_id, job["thread"]))
            job["session_id"] = session_id
            label = self.label_for(job)
            self._event(db, job, "status", f"Bound to {label} session " + session_id)

    def workflow_spec(self, thread_id):
        """The thread's routed workflow and its bound spec/protocol files, read from the project on disk."""
        with self.connect() as db:
            thread = self._thread(db, thread_id)
        project_dir = hub_projects.project_directory(thread.get("project") or "") or None
        return {**workflow_hub.spec_view(project_dir, thread.get("workflow_state")),
                "choice": thread.get("workflow") or "", "flag": workflow_hub.flag()}

    def workflow_state(self, thread_id):
        with self.connect() as db:
            row = db.execute("SELECT workflow_state FROM threads WHERE id=?", (thread_id,)).fetchone()
        return row["workflow_state"] if row else ""

    def set_workflow_state(self, thread_id, state):
        with self.connect() as db:
            db.execute("UPDATE threads SET workflow_state=? WHERE id=?",
                       (json.dumps(state) if state else "", thread_id))

    def settings(self, thread_id):
        """Current per-thread runtime settings (read fresh at turn start and for each permission request)."""
        with self.connect() as db:
            row = db.execute("SELECT model,mode,effort,permission FROM threads WHERE id=?", (thread_id,)).fetchone()
        if not row:
            raise ValueError("Thread not found.")
        return {**dict(row), "permission": row["permission"] or "allow-all"}

    def prior_turns(self, job):
        """Whether earlier turns of this thread ran at all, and whether one completed (its session is bound)."""
        with self.connect() as db:
            ran = db.execute("SELECT 1 FROM jobs WHERE thread=? AND id<? AND status IN "
                             "('done','failed','interrupted','cancelled') LIMIT 1", (job["thread"], job["id"])).fetchone()
            done = db.execute("SELECT 1 FROM jobs WHERE thread=? AND id<>? AND status='done' LIMIT 1",
                              (job["thread"], job["id"])).fetchone()
        return {"ran": bool(ran), "done": bool(done)}

    def cancelled(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            return not row or row["status"] != "running"

    def stop(self, thread_id):
        with self.transaction() as db:
            self._thread(db, thread_id)
            self._cancel(db, "thread=?", (thread_id,), "Stop requested. Changes already made are not undone.")
        return {"ok": True}

    def event(self, job, kind, text):
        if not text:
            return
        label = self.label_for(job)
        if len(text) > 16000:
            text = text[:16000] + f"\n[Report truncated; full details remain in the {label} session.]"
        # Never echo the operator credential even if a command prints it.
        text = text.replace(self.key, "[operator key redacted]")
        with self.connect() as db:
            self._event(db, job, kind, text)

    def finish(self, job, status, response="", error=""):
        error = error.replace(self.key, "[operator key redacted]")[:16000]
        label = self.label_for(job)
        with self.transaction() as db:
            current = db.execute("SELECT status FROM jobs WHERE id=?", (job["id"],)).fetchone()
            if not current or current["status"] not in ("running", "cancelling"):
                return
            if current["status"] == "cancelling":
                status, response = "cancelled", ""
                error = "Stopped. Review activity before continuing; prior changes are not undone."
            db.execute("UPDATE jobs SET status=?,finished=?,error=? WHERE id=?",
                       (status, time.time(), error, job["id"]))
            declared_status = STATUS_LINE.findall(response)
            link = db.execute("SELECT task FROM task_links WHERE thread=?", (job["thread"],)).fetchone()
            if link:
                found = STATUS_LINE.findall(response)
                outcome = "needs_input" if status == "done" else "failed" if status == "failed" else "stopped"
                if status == "done" and found and found[-1] == "DONE":
                    outcome = "done"
                elif status == "done" and found and found[-1] == "IN_PROGRESS":
                    outcome = "working"
                db.execute("UPDATE task_links SET outcome=?,applied=0 WHERE task=?", (outcome, link["task"]))
                response = STATUS_LINE.sub("", response).rstrip()
            if status == "done" and response:
                if declared_status[-1:] == ["DONE"]:
                    cancelled = db.execute("UPDATE watches SET state='cancelled',finished=?,outcome='Task reported done.' "
                                           "WHERE thread=? AND state='armed'", (time.time(), job["thread"])).rowcount
                    if cancelled:
                        self._event(db, job, "status", f"Task reported done: {cancelled} active watch(es) cancelled.")
                else:
                    self.register_watches(db, job, response)
                spawned = self.spawn_from_report(db, job, response)
                if spawned:
                    self._event(db, job, "status", f"Astra spawned {spawned} agent(s).")
                project = db.execute("SELECT project FROM threads WHERE id=?", (job["thread"],)).fetchone()
                if project and project["project"] and declared_status[-1:] != ["IN_PROGRESS"] \
                        and wants_log_reminder(response):
                    self._event(db, job, "status", LOG_REMINDER)
            if response:
                response = response.replace(self.key, "[operator key redacted]")
                if len(response) > 64000:
                    response = response[:64000] + f"\n[Reply truncated; see {label} session.]"
                db.execute(
                    "INSERT INTO messages(thread,role,text,created,job) VALUES(?,'assistant',?,?,?)",
                    (job["thread"], response, time.time(), job["id"]),
                )
            self._event(db, job, "status", error or "Completed.")
            db.execute("UPDATE jobs SET draft='' WHERE id=?", (job["id"],))
            if status != "done":
                # An interrupt-and-send message (resume=1) is the operator's intended next turn.
                self._cancel(db, "thread=? AND resume=0", (job["thread"],),
                             "Not run after an interrupted or failed turn. Review activity and send a new request.")

    @staticmethod
    def _watch_view(row):
        params = json.loads(row["params"])
        return {"id": row["id"], "kind": row["kind"], "state": row["state"], "note": params.get("note", ""),
                "expires": row["expires"], "outcome": row["outcome"]}

    def _watch_event(self, db, thread, text):
        job = db.execute("SELECT id FROM jobs WHERE thread=? ORDER BY id DESC LIMIT 1", (thread,)).fetchone()
        if job:
            self._event(db, {"thread": thread, "id": job["id"]}, "status", text.replace(self.key, "[operator key redacted]"))

    def register_watches(self, db, job, response):
        """Arm watches declared in a hub-watch block; the coordinator wakes the thread when one fires."""
        specs, error = waiters.specs_in(response)
        if error:
            self._event(db, job, "status", "Waiting not set up: " + error)
            return 0
        return self.arm_specs(db, job, specs)

    def arm_specs(self, db, job, specs):
        now = time.time()
        armed = db.execute("SELECT count(*) FROM watches WHERE thread=? AND state='armed'", (job["thread"],)).fetchone()[0]
        count = 0
        for spec in specs[:waiters.MAX_PER_TURN]:
            try:
                built = waiters.build(spec, now)
            except ValueError as error:
                self._event(db, job, "status", f"Waiting not set up for one watch: {error}")
                continue
            duplicate = db.execute("SELECT id FROM watches WHERE thread=? AND dedupe=? AND state='armed'",
                                   (job["thread"], built["key"])).fetchone()
            if duplicate:
                self._event(db, job, "status", f"Already waiting: watch #{duplicate['id']} {built['description']}.")
                continue
            if armed + count >= waiters.MAX_ARMED_PER_THREAD:
                self._event(db, job, "status", f"Waiting not set up: this thread already has {waiters.MAX_ARMED_PER_THREAD} active watches.")
                break
            number = db.execute(
                "INSERT INTO watches(thread,kind,params,state_data,dedupe,created,expires) VALUES(?,?,?,?,?,?,?)",
                (job["thread"], built["kind"], json.dumps(built["params"]),
                 json.dumps(waiters.arm_state(built["kind"], built["params"])), built["key"], now, built["expires"]),
            ).lastrowid
            note = f" ({built['params']['note']})" if built["params"]["note"] else ""
            self._event(db, job, "status", f"Waiting: watch #{number} {built['description']}{note}. The agent sleeps until then.")
            count += 1
        return count

    def authorize(self, db, token):
        """The running job a hubctl token belongs to; tokens die with their job."""
        if not isinstance(token, str) or len(token) < 16:
            raise ValueError("Missing or invalid HUB_JOB_TOKEN; hubctl only works inside an agent turn.")
        job = db.execute("SELECT * FROM jobs WHERE token=? AND status='running'", (token,)).fetchone()
        if not job:
            raise ValueError("This agent turn is no longer running, so its hubctl token has expired.")
        return dict(job)

    def ctl_watch(self, token, specs):
        with self.transaction() as db:
            job = self.authorize(db, token)
            return self.arm_specs(db, job, specs if isinstance(specs, list) else [])

    def ctl_run(self, token, argv, cwd=None, extra=(), max_seconds=None):
        """Start a command detached and supervised: own session, log file, exit code file, exit watch."""
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError("A command is required.")
        with self.transaction() as db:
            job = self.authorize(db, token)
            runs = self.directory / "runs"
            runs.mkdir(mode=0o700, exist_ok=True)
            number = db.execute("SELECT coalesce(max(id),0)+1 FROM runs").fetchone()[0]
            log, status = runs / f"{number}.log", runs / f"{number}.status"
            with open(log, "ab") as out:
                process = subprocess.Popen(
                    ["/bin/sh", "-c", '"$@"; echo $? > "$0"', str(status), *argv],
                    cwd=cwd or str(Path.home()), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                    start_new_session=True, env=clean_agent_env())
            db.execute("INSERT INTO runs(id,thread,command,pid,log,status_file,started) VALUES(?,?,?,?,?,?,?)",
                       (number, job["thread"], " ".join(argv)[:500], process.pid, str(log), str(status), time.time()))
            self._event(db, job, "status", f"Run #{number} started (PID {process.pid}): {' '.join(argv)[:200]}. Log: {log}".replace(self.key, "[operator key redacted]"))
            specs = [{"kind": "exit", "pid": process.pid, "status_file": str(status), "log": str(log),
                      "note": f"run #{number}", **({"max_seconds": max_seconds} if max_seconds else {})}] + list(extra)
            for spec in specs:
                spec["run"] = number
                if spec.get("kind") in ("log", "stall"):
                    spec["path"] = str(log)
                    spec.setdefault("note", f"run #{number}")
            self.arm_specs(db, job, specs)
            threading.Thread(target=process.wait, daemon=True).start()
            return {"run": number, "pid": process.pid, "log": str(log), "status_file": str(status)}

    def ctl_kill(self, token, number):
        with self.transaction() as db:
            job = self.authorize(db, token)
            run = db.execute("SELECT * FROM runs WHERE id=? AND thread=?", (number, job["thread"])).fetchone()
            if not run:
                raise ValueError("Run not found in this thread.")
            # Never signal a recycled PID: a finished run has already written its status file.
            if not os.path.exists(run["status_file"]) and waiters.pid_alive(run["pid"]):
                try:
                    os.killpg(run["pid"], 15)
                except ProcessLookupError:
                    pass
            self._event(db, job, "status", f"Run #{number} was stopped by the agent.")
            return {"ok": True}

    def ctl_list(self, token):
        with self.connect() as db:
            job = self.authorize(db, token)
            return self.watch_overview(db, job["thread"])

    @staticmethod
    def watch_overview(db, thread):
        runs = []
        for row in db.execute("SELECT * FROM runs WHERE thread=? ORDER BY id DESC LIMIT 20", (thread,)):
            code = waiters.tail(row["status_file"]).strip()
            runs.append({"id": row["id"], "pid": row["pid"], "command": row["command"], "log": row["log"],
                         "state": "running" if waiters.pid_alive(row["pid"]) else
                         ("finished" if code == "0" else f"crashed (exit {code or 'unknown'})")})
        return {"runs": runs, "watches": [AgentStore._watch_view(row) for row in db.execute(
            "SELECT * FROM watches WHERE thread=? ORDER BY id DESC LIMIT 30", (thread,))]}

    def cancel_watch(self, thread_id, watch_id):
        with self.transaction() as db:
            self._thread(db, thread_id)
            row = db.execute("SELECT * FROM watches WHERE id=? AND thread=? AND state='armed'",
                             (watch_id, thread_id)).fetchone()
            if not row:
                raise ValueError("Active watch not found.")
            note = json.loads(row["params"]).get("note") or row["kind"]
            notice = (f"Operator cancelled wait #{watch_id} ({note}) from the hub UI; it will not wake this thread. "
                      "Do not report it as armed (list_waits shows the current waits).")
            db.execute("UPDATE watches SET state='cancelled',finished=?,outcome='Cancelled by the operator.',notice=? "
                       "WHERE id=?", (time.time(), notice[:1000], watch_id))
            self._watch_event(db, thread_id, f"Watch #{watch_id} ({note}) cancelled by the operator. The agent will not "
                                             "be woken by it and is told at the start of its next turn.")
        return {"ok": True}

    def ack_notices(self, job):
        """The notices claimed with `job` were delivered in its prompt; do not repeat them."""
        ids = [item["watch"] for item in job.get("notices") or []]
        if ids:
            with self.connect() as db:
                db.execute(f"UPDATE watches SET notice='' WHERE id IN ({','.join('?' * len(ids))})", ids)

    def check_watches(self, now=None):
        """Evaluate armed watches; wake the owning thread (once) when one fires. Returns wakes queued."""
        now = time.time() if now is None else now
        with self.connect() as db:
            rows = [dict(row) for row in db.execute("SELECT * FROM watches WHERE state='armed' ORDER BY id")]
        woken = 0
        for row in rows:
            row["params"] = json.loads(row["params"])
            row["state_data"] = json.loads(row["state_data"])
            try:
                result = waiters.evaluate(row, now)
            except Exception as error:
                result = (f"the watch could not be checked ({type(error).__name__})", "")
            with self.transaction() as db:
                current = db.execute("SELECT state FROM watches WHERE id=?", (row["id"],)).fetchone()
                if not current or current["state"] != "armed":
                    continue
                if result is None:
                    db.execute("UPDATE watches SET state_data=? WHERE id=?", (json.dumps(row["state_data"]), row["id"]))
                    continue
                woken += self._fire_watch(db, row, *result, now)
        return woken

    def _fire_watch(self, db, row, reason, evidence, now):
        thread = db.execute("""
            SELECT t.closed, t.archived, c.enabled FROM threads t JOIN channels c ON c.id=t.channel WHERE t.id=?
        """, (row["thread"],)).fetchone()
        number = row["id"]

        def settle(state, outcome):
            db.execute("UPDATE watches SET state=?,finished=?,outcome=? WHERE id=?", (state, now, outcome[:300], number))

        if not thread or thread["closed"] or thread["archived"] or not thread["enabled"]:
            settle("cancelled", "Thread is closed, archived or has AI turned off.")
            self._watch_event(db, row["thread"], f"Watch #{number} ended without waking the agent: the thread is closed, archived or has AI turned off.")
            return 0
        fired = db.execute("SELECT count(*) FROM watches WHERE thread=? AND state='fired'", (row["thread"],)).fetchone()[0]
        if fired >= waiters.MAX_WAKES_PER_THREAD:
            settle("cancelled", "Wake limit reached.")
            self._watch_event(db, row["thread"], f"Watch #{number} fired ({reason}) but the agent was not woken: this thread reached its limit of {waiters.MAX_WAKES_PER_THREAD} wake-ups. Reply to continue.")
            return 0
        settle("fired", reason)
        if row["kind"] == "exit" and "run" in row["params"]:
            # The run is over, so its other watches (stall, log) can no longer be meaningful.
            for other in db.execute("SELECT id,params FROM watches WHERE thread=? AND state='armed'", (row["thread"],)).fetchall():
                if json.loads(other["params"]).get("run") == row["params"]["run"]:
                    db.execute("UPDATE watches SET state='cancelled',finished=?,outcome='Run ended.' WHERE id=?", (now, other["id"]))
                    self._watch_event(db, row["thread"], f"Watch #{other['id']} ended: run #{row['params']['run']} is over.")
        note = row["params"].get("note")
        evidence = evidence.replace(self.key, "[operator key redacted]")
        text = f"[Hub wake-up] Watch #{number} fired: {reason}."
        if note:
            text += f"\nYour note when arming it: {note}"
        if evidence:
            text += f"\nEvidence (latest output):\n```\n{evidence}\n```"
        text += ("\nInspect the current state and continue. To keep waiting, register a new wait (schedule_wakeup or "
                 f"wait_for_* via `python3 {Path(__file__).resolve().parent / 'hub_mcp.py'} call <tool> '<json>'`, hubctl, "
                 "or a hub-watch block at the end of your reply); otherwise report your result.")
        self._watch_event(db, row["thread"], f"Woke: watch #{number} fired - {reason}. Resuming the agent.")
        message = db.execute("INSERT INTO messages(thread,role,text,created,nonce) VALUES(?,'user',?,?,?)",
                             (row["thread"], text, now, str(uuid.uuid4()))).lastrowid
        queued = db.execute("INSERT INTO jobs(thread,message,status,created) VALUES(?,?,'queued',?)",
                            (row["thread"], message, now)).lastrowid
        db.execute("UPDATE messages SET job=? WHERE id=?", (queued, message))
        db.execute("UPDATE task_links SET outcome='working',applied=0 WHERE thread=?", (row["thread"],))
        return 1

    def recover(self):
        with self.transaction() as db:
            for job in db.execute("SELECT * FROM jobs WHERE status IN ('running','cancelling')").fetchall():
                reason = "Coordinator restarted during this turn. Not replayed: review activity before continuing."
                db.execute("UPDATE jobs SET status='interrupted',finished=?,error=? WHERE id=?",
                           (time.time(), reason, job["id"]))
                self._event(db, job, "status", reason)
                self._cancel(db, "thread=?", (job["thread"],), reason)
            db.execute("UPDATE approvals SET state='cancelled',answered=? WHERE state='pending'", (time.time(),))

    def heartbeat(self):
        with self.connect() as db:
            db.execute("INSERT INTO service(id,heartbeat) VALUES(1,?) "
                       "ON CONFLICT(id) DO UPDATE SET heartbeat=excluded.heartbeat", (time.time(),))

    def summary(self):
        with self.connect() as db:
            return {
                "channels": [dict(row) for row in db.execute("SELECT * FROM channels")],
                "threads": [dict(row) for row in db.execute("SELECT * FROM threads")],
                "jobs": [dict(row) for row in db.execute(
                    "SELECT id,thread,status,error FROM jobs ORDER BY id DESC LIMIT 30"
                )],
            }


if __name__ == "__main__":
    store = AgentStore(Path(__file__).parent / "data/agents")
    print(json.dumps(store.summary(), indent=2))
