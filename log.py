"""Research log: linked, revisioned entries for pipelines, changes, results and findings.

The hub is the only writer. Agents report entries in fenced ``log-json`` blocks in their
replies; the server applies them (see ``parse_log_blocks`` and ``LogStore.apply_agent_report``).
"""

import json
import os
import re
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from projects import check_project

KINDS = ("direction", "prior-art", "method", "intervention", "experiment", "diagnosis", "insight", "decision",
         "correction")
LEGACY_KINDS = {"pipeline": "method", "change": "intervention", "result": "experiment", "finding": "insight"}
STATUSES = ("proposed", "running", "done", "abandoned")
EVIDENCE = ("proposed", "preliminary", "supported", "inconclusive", "contradicted", "superseded")
VERDICTS = ("CONTINUE", "ITERATE", "INCONCLUSIVE", "NO-GO")
RELATIONS = ("builds_on", "implements", "modifies", "evaluates", "compares_to", "diagnoses", "supports",
             "contradicts", "supersedes", "corrects", "motivates")
BLOCK_ORIGINS = ("original", "borrowed", "modified")
INTERVENTION_BASIS = ("hypothesis", "established")
PROTOCOL = Path(__file__).resolve().parent / "docs" / "RESEARCH_LOG_PROTOCOL.md"
IMAGE_SUFFIXES = (".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif")
ASSET_SUFFIXES = IMAGE_SUFFIXES + (".ply",)  # scene3d point clouds
MAX_ENTRIES = 2000
MAX_PARENTS = 12
MAX_DIAGRAMS = 6
MAX_TABLES = 10
MAX_COLUMNS = 16
MAX_ROWS = 200
MAX_LINKS = 30
MAX_HISTORY = 100
MAX_COMMENTS = 300
MAX_BLOCK_ENTRIES = 10
MAX_BLOCKS = 24
MAX_NOTES = 30
EDITABLE = (
    "title", "project", "kind", "status", "evidence", "verdict", "direction", "tags", "summary", "body",
    "contract", "blocks", "interventions", "limitations", "next_steps", "parents", "diagrams", "results",
    "prior_art", "intervention_points", "artifacts", "issues", "thread", "channel",
)
DEFAULTS = {
    "evidence": "proposed", "verdict": "", "direction": "", "tags": [], "contract": {}, "blocks": [],
    "interventions": [], "limitations": [], "next_steps": [], "intervention_points": [],
}

LOG_BLOCK = re.compile(r"```log-json\s*(\{.*?\}|\[.*?\])\s*```", re.S)
LOG_NONE = re.compile(r"^\s*LOG:\s*none\b", re.M | re.I)
ASSET_PATH = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*$")
LOG_REF = re.compile(r"^(?:log)?#?(\d+)$", re.I)
COMPONENT_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,23}$")


def upgrade(entry):
    """Bring an entry stored by an older schema up to the current one (in place)."""
    entry["kind"] = LEGACY_KINDS.get(entry.get("kind"), entry.get("kind", "method"))
    if entry.get("status") == "superseded":
        entry["status"] = "done"
        entry.setdefault("evidence", "superseded")
    for parent in entry.get("parents", []):
        parent.setdefault("block", "")
    for key, value in DEFAULTS.items():
        entry.setdefault(key, copy(value))
    return entry


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def copy(value):
    return json.loads(json.dumps(value))


class LogConflict(ValueError):
    def __init__(self, message, current=None):
        super().__init__(message)
        self.current = current


def parse_log_blocks(text):
    """Every entry an agent reported in ```log-json blocks, or an error string per bad block."""
    entries, errors = [], []
    for match in LOG_BLOCK.finditer(text or ""):
        try:
            data = json.loads(match.group(1))
        except ValueError as error:
            errors.append(f"log-json block is not valid JSON ({error.msg} at line {error.lineno}).")
            continue
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            data = data["entries"]
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                entries.append(item)
            else:
                errors.append("Each log entry must be a JSON object.")
    if len(entries) > MAX_BLOCK_ENTRIES:
        errors.append(f"Only the first {MAX_BLOCK_ENTRIES} log entries in a reply are applied.")
        entries = entries[:MAX_BLOCK_ENTRIES]
    return entries, errors


def wants_log_reminder(response):
    """True when a reply neither logs an entry nor states explicitly that no log entry is needed."""
    return bool(response) and "```log-json" not in response and not LOG_NONE.search(response)


LOG_GUIDE = """RESEARCH LOG (mandatory; protocol: {protocol})
The Log tab is the project's research knowledge graph: what we built, learned and decided, and where to intervene
next. It records knowledge, not agent activity. BEFORE finishing any research task, read the protocol file above
(sections 4 and 11 at least), search the existing entries in {log_file} (read-only), then either file or update an
entry, or end with a line exactly: LOG: none (short reason). Log new directions, prior-art findings, methods and
pipelines, scientifically meaningful changes, experiments, failures, insights, corrections and decisions. Do not log
routine engineering, refactors or UI tweaks.
File it by ending your final reply with a fenced block; the hub applies it and is the only writer:
```log-json
{"title": "...", "kind": "direction|prior-art|method|intervention|experiment|diagnosis|insight|decision|correction",
 "status": "proposed|running|done|abandoned", "evidence": "proposed|preliminary|supported|inconclusive|contradicted|superseded",
 "verdict": "CONTINUE|ITERATE|INCONCLUSIVE|NO-GO (optional)", "direction": "research direction", "tags": [],
 "summary": "executive summary: question, what we did, what we learned, implication",
 "contract": {"inputs": [], "outputs": [], "success_criteria": []},
 "diagrams": [{"title": "Pipeline", "format": "mermaid", "source": "flowchart LR\n enc[Encoder] --> match[Match]:::intervene"}],
 "blocks": [{"id": "match", "name": "...", "summary": "one line", "inputs": "...", "outputs": "...",
             "origin": "original|borrowed|modified", "source": "file:line", "details": "markdown + LaTeX $...$"}],
 "interventions": [{"id": "I1", "block": "match", "title": "...", "change": "...", "observable": "...",
                    "basis": "hypothesis|established"}],
 "results": [{"title": "...", "columns": ["Model", "Dataset", "R@1 \u2191"], "rows": [["X", "Y", "0.610"]],
              "source": "run/commit/file", "note": "n, protocol"}],
 "limitations": [], "next_steps": [], "prior_art": [{"title": "...", "url": "https://...", "note": "relevance"}],
 "parents": [{"number": 3, "relation": "builds_on|implements|modifies|evaluates|compares_to|diagnoses|supports|contradicts|supersedes|corrects|motivates", "block": "I2 (optional)"}],
 "artifacts": [{"label": "...", "path": "/abs/path or URL"}], "issues": [],
 "body": "## Motivation / ## Methodology / ## Interpretation (observations, interpretation, unknowns, implications) / ## Conclusion"}
```
Prior art: cite sources inline where used ([title](url) or log#N) and list them in prior_art. When a paper, method
or dataset shapes the work (we build on, implement, evaluate, compare to or contradict it) or several reports cite it,
it gets its own "kind": "prior-art" node (search first; one node per source, reused) and citing entries list it in
parents with that relation, so the graph draws arrows from it.
Key rules: methods need contract, a pipeline diagram whose Mermaid node ids equal block ids, blocks with no undefined
operations, and interventions with stable ids. All maths in LaTeX. Report numbers exactly as measured, quoted as strings
("0.770"), with their protocol. Disclose failures, negative results and limitations; never invent results or
citations. Revise an entry with "number": N (only the changed fields; history is kept). Several entries:
{"entries": [...]}, linking within the reply via {"key": "a"} and {"parents": [{"key": "a"}]}. Images go under
{assets}, referenced as {"format": "image", "path": "<relative path>"}. Put the entry link (log#N) in your final
summary.
"""


def log_guide(assets, log_file):
    return (LOG_GUIDE.replace("{assets}", str(assets)).replace("{log_file}", str(log_file))
            .replace("{protocol}", str(PROTOCOL)))


class LogStore:
    """Revisioned research-log entries persisted atomically to one JSON file."""

    def __init__(self, path, assets=None):
        self.path = Path(path)
        self.assets = Path(assets) if assets else self.path.parent / "log-assets"
        self.lock = threading.RLock()
        self.entries = []
        self.next_number = 1
        self.next_comment = 1
        self.agent_cursor = 0
        if self.path.exists():
            data = json.loads(self.path.read_text())
            self.entries = [upgrade(entry) for entry in data.get("entries", [])]
            self.next_number = int(data.get("next_number", 1))
            self.next_comment = int(data.get("next_comment", 1))
            self.agent_cursor = int(data.get("agent_cursor", 0))

    # ---- persistence ----
    @staticmethod
    def _atomic_write(path, content):
        fd, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def _save(self):
        self.path.parent.mkdir(exist_ok=True, mode=0o700)
        content = json.dumps({
            "entries": self.entries,
            "next_number": self.next_number,
            "next_comment": self.next_comment,
            "agent_cursor": self.agent_cursor,
        }).encode()
        if self.path.exists():
            self._atomic_write(Path(str(self.path) + ".bak"), self.path.read_bytes())
        self._atomic_write(self.path, content)

    def _find(self, number):
        return next((entry for entry in self.entries if entry["number"] == number), None)

    # ---- validation ----
    @staticmethod
    def _str(value, name, limit, required=False, strip=True):
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ValueError(f"{name} must be text.")
        if strip:
            value = value.strip()
        if required and not value:
            raise ValueError(f"{name} is required.")
        if len(value) > limit:
            raise ValueError(f"{name} must be at most {limit} characters.")
        return value

    @staticmethod
    def _list(value, name, limit):
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError(f"{name} must be a list.")
        if len(value) > limit:
            raise ValueError(f"{name} may have at most {limit} items.")
        return value

    @staticmethod
    def _url(value, name):
        value = LogStore._str(value, name, 2000, required=True)
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError(f"{name} must be an http(s) URL.")
        return value

    def asset_file(self, relative):
        """Resolve a log asset path, refusing anything that escapes the asset directory."""
        if not isinstance(relative, str) or not ASSET_PATH.match(relative) or ".." in relative.split("/"):
            return None
        root = self.assets.resolve()
        file = (root / relative).resolve()
        if not file.is_relative_to(root) or file.suffix.lower() not in ASSET_SUFFIXES:
            return None
        return file

    @staticmethod
    def _ref(value):
        """An entry number from 3, "3", "#3" or "log#3"."""
        if isinstance(value, bool):
            raise ValueError("parent must be an entry number.")
        if isinstance(value, int):
            return value
        match = LOG_REF.match(value.strip()) if isinstance(value, str) else None
        if not match:
            raise ValueError("parent must be an entry number such as 3 or log#3.")
        return int(match.group(1))

    def _parents(self, value, keys):
        clean, seen = [], set()
        for item in self._list(value, "parents", MAX_PARENTS):
            relation, block = "builds_on", ""
            if isinstance(item, dict):
                relation = item.get("relation", "builds_on")
                block = self._str(item.get("block"), "parent block", 24)
                if "key" in item and "number" not in item:
                    if item["key"] not in keys:
                        raise ValueError(f"parent key {item['key']!r} does not match an entry in this report.")
                    number = keys[item["key"]]
                else:
                    number = self._ref(item.get("number", item.get("id")))
            else:
                number = self._ref(item)
            if relation not in RELATIONS:
                raise ValueError(f"relation must be one of: {', '.join(RELATIONS)}.")
            target = self._find(number)
            if target is None:
                raise ValueError(f"parent log#{number} does not exist.")
            if block and block not in self._component_ids(target):
                raise ValueError(f"log#{number} has no block or intervention point {block!r}.")
            if (number, block) not in seen:
                seen.add((number, block))
                clean.append({"number": number, "relation": relation, "block": block})
        return clean

    @staticmethod
    def _component_ids(entry):
        return {b["id"] for b in entry.get("blocks", [])} | {i["id"] for i in entry.get("interventions", [])}

    def _notes(self, value, name, limit=MAX_NOTES):
        """A list of short markdown items; a single string becomes one item."""
        if isinstance(value, str):
            value = [value] if value.strip() else []
        return [self._str(item, name, 3000, required=True) for item in self._list(value, name, limit)]

    def _contract(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("contract must be an object with inputs, outputs and success_criteria.")
        clean = {}
        for key in ("inputs", "outputs", "success_criteria"):
            items = self._notes(value.get(key), f"contract {key}", 20)
            if items:
                clean[key] = items
        return clean

    def _component_id(self, value, name, seen):
        value = self._str(value, name, 24, required=True)
        if not COMPONENT_ID.match(value):
            raise ValueError(f"{name} {value!r} must start with a letter and use letters, digits, - or _.")
        if value in seen:
            raise ValueError(f"{name} {value!r} is used twice in this entry.")
        seen.add(value)
        return value

    def _blocks(self, value, seen):
        clean = []
        for item in self._list(value, "blocks", MAX_BLOCKS):
            if not isinstance(item, dict):
                raise ValueError("Each block must be an object.")
            origin = item.get("origin") or ""
            if origin and origin not in BLOCK_ORIGINS:
                raise ValueError(f"block origin must be one of: {', '.join(BLOCK_ORIGINS)}.")
            clean.append({
                "id": self._component_id(item.get("id"), "block id", seen),
                "name": self._str(item.get("name"), "block name", 120, required=True),
                "summary": self._str(item.get("summary"), "block summary", 400),
                "inputs": self._str(item.get("inputs"), "block inputs", 1000),
                "outputs": self._str(item.get("outputs"), "block outputs", 1000),
                "details": self._str(item.get("details"), "block details", 20000, strip=False),
                "source": self._str(item.get("source"), "block source", 500),
                "origin": origin,
            })
        return clean

    def _interventions(self, value, seen, blocks):
        clean = []
        for item in self._list(value, "interventions", MAX_BLOCKS):
            if not isinstance(item, dict):
                raise ValueError("Each intervention must be an object.")
            block = self._str(item.get("block"), "intervention block", 24)
            if block and block not in blocks:
                raise ValueError(f"intervention block {block!r} is not one of this entry's blocks.")
            basis = item.get("basis") or "hypothesis"
            if basis not in INTERVENTION_BASIS:
                raise ValueError(f"intervention basis must be one of: {', '.join(INTERVENTION_BASIS)}.")
            clean.append({
                "id": self._component_id(item.get("id"), "intervention id", seen),
                "block": block,
                "title": self._str(item.get("title"), "intervention title", 160, required=True),
                "change": self._str(item.get("change"), "intervention change", 2000),
                "observable": self._str(item.get("observable"), "intervention observable", 1000),
                "basis": basis,
            })
        return clean

    def _diagrams(self, value):
        clean = []
        for item in self._list(value, "diagrams", MAX_DIAGRAMS):
            if not isinstance(item, dict):
                raise ValueError("Each diagram must be an object.")
            fmt = item.get("format", "mermaid")
            diagram = {
                "title": self._str(item.get("title"), "diagram title", 200),
                "caption": self._str(item.get("caption"), "diagram caption", 2000),
                "format": fmt,
            }
            if fmt == "mermaid":
                diagram["source"] = self._str(item.get("source"), "diagram source", 20000, required=True, strip=False)
            elif fmt == "image":
                path = item.get("path")
                file = self.asset_file(path)
                if file is None:
                    raise ValueError(
                        f"diagram path must be a relative {'/'.join(IMAGE_SUFFIXES)} file inside {self.assets}.")
                if not file.is_file():
                    raise ValueError(f"diagram image {path} was not found in {self.assets}.")
                diagram["path"] = path
            else:
                raise ValueError("diagram format must be mermaid or image.")
            clean.append(diagram)
        return clean

    def _results(self, value):
        clean = []
        for item in self._list(value, "results", MAX_TABLES):
            if not isinstance(item, dict):
                raise ValueError("Each result table must be an object.")
            columns = [self._str(c, "column", 120) for c in self._list(item.get("columns"), "columns", MAX_COLUMNS)]
            if not columns:
                raise ValueError("A result table needs columns.")
            rows = []
            for row in self._list(item.get("rows"), "rows", MAX_ROWS):
                if not isinstance(row, list) or len(row) > len(columns):
                    raise ValueError("Each result row must be a list no longer than its columns.")
                cells = []
                for cell in row:
                    if cell is None or isinstance(cell, bool) or isinstance(cell, (int, float)):
                        cells.append(cell)
                    else:
                        cells.append(self._str(cell, "cell", 500))
                rows.append(cells)
            clean.append({
                "title": self._str(item.get("title"), "table title", 200),
                "columns": columns,
                "rows": rows,
                "note": self._str(item.get("note"), "table note", 2000),
                "source": self._str(item.get("source"), "table source", 500),
            })
        return clean

    def _prior_art(self, value):
        clean = []
        for item in self._list(value, "prior_art", MAX_LINKS):
            if not isinstance(item, dict):
                raise ValueError("Each prior_art item must be an object.")
            clean.append({
                "title": self._str(item.get("title"), "prior_art title", 300, required=True),
                "url": self._url(item.get("url"), "prior_art url"),
                "note": self._str(item.get("note"), "prior_art note", 1000),
            })
        return clean

    def _artifacts(self, value):
        clean = []
        for item in self._list(value, "artifacts", MAX_LINKS):
            if isinstance(item, str):
                item = {"path": item}
            if not isinstance(item, dict):
                raise ValueError("Each artifact must be a path, URL or {label, path} object.")
            path = self._str(item.get("path") or item.get("url"), "artifact path", 1000, required=True)
            if "://" in path:
                path = self._url(path, "artifact url")
            elif not path.startswith("/"):
                raise ValueError("artifact path must be absolute or an http(s) URL.")
            clean.append({"label": self._str(item.get("label"), "artifact label", 200) or path.rsplit("/", 1)[-1],
                          "path": path})
        return clean

    def _clean(self, body, creating, keys=None, number=None):
        if not isinstance(body, dict):
            raise ValueError("Invalid request.")
        clean = {}
        if creating or "title" in body:
            clean["title"] = self._str(body.get("title"), "title", 200, required=True)
        body = dict(body)
        if body.get("kind") in LEGACY_KINDS:
            body["kind"] = LEGACY_KINDS[body["kind"]]
        if body.get("status") == "superseded":
            del body["status"]
            body.setdefault("evidence", "superseded")
        if isinstance(body.get("verdict"), str):
            body["verdict"] = body["verdict"].strip().upper().replace("NOGO", "NO-GO")
        for key, allowed in (("kind", KINDS), ("status", STATUSES), ("evidence", EVIDENCE)):
            if key in body:
                if body[key] not in allowed:
                    raise ValueError(f"{key} must be one of: {', '.join(allowed)}.")
                clean[key] = body[key]
        if "verdict" in body:
            if body["verdict"] not in ("", None) + VERDICTS:
                raise ValueError(f"verdict must be one of: {', '.join(VERDICTS)} (or empty).")
            clean["verdict"] = body["verdict"] or ""
        if "direction" in body:
            clean["direction"] = self._str(body["direction"], "direction", 120)
        if "tags" in body:
            tags = [self._str(t, "tag", 40, required=True).lower() for t in self._list(body["tags"], "tags", 12)]
            clean["tags"] = list(dict.fromkeys(tags))
        if "contract" in body:
            clean["contract"] = self._contract(body["contract"])
        for key in ("limitations", "next_steps"):
            if key in body:
                clean[key] = self._notes(body[key], key.replace("_", " "))
        if "blocks" in body or "interventions" in body:
            current = self._find(number) if number else None
            seen = set()
            blocks = self._blocks(body["blocks"], seen) if "blocks" in body else (current or {}).get("blocks", [])
            if "blocks" not in body:
                seen.update(b["id"] for b in blocks)
            if "blocks" in body:
                clean["blocks"] = blocks
            if "interventions" in body:
                clean["interventions"] = self._interventions(body["interventions"], seen, {b["id"] for b in blocks})
            else:
                ids = {b["id"] for b in blocks}
                for item in (current or {}).get("interventions", []):
                    if item["id"] in ids:
                        raise ValueError(f"block id {item['id']!r} is already an intervention id.")
                    if item["block"] and item["block"] not in ids:
                        raise ValueError(f"intervention {item['id']} targets block {item['block']!r}; keep it.")
        if "project" in body:
            clean["project"] = check_project(body["project"] or "")
        if "summary" in body:
            clean["summary"] = self._str(body["summary"], "summary", 1500)
        if "body" not in body and "body_md" in body:
            body = {**body, "body": body["body_md"]}
        if "body" in body:
            clean["body"] = self._str(body["body"], "body", 60000, strip=False)
        if "parents" in body:
            clean["parents"] = self._parents(body["parents"], keys or {})
        if "diagrams" in body:
            clean["diagrams"] = self._diagrams(body["diagrams"])
        if "results" in body:
            clean["results"] = self._results(body["results"])
        if "prior_art" in body:
            clean["prior_art"] = self._prior_art(body["prior_art"])
        if "artifacts" in body:
            clean["artifacts"] = self._artifacts(body["artifacts"])
        if "intervention_points" in body:
            clean["intervention_points"] = [
                self._str(item, "intervention point", 1000, required=True)
                for item in self._list(body["intervention_points"], "intervention_points", MAX_LINKS)
            ]
        if "issues" in body:
            issues = self._list(body["issues"], "issues", MAX_LINKS)
            if not all(isinstance(n, int) and not isinstance(n, bool) and n > 0 for n in issues):
                raise ValueError("issues must be a list of issue numbers.")
            clean["issues"] = sorted(set(issues))
        for key in ("thread", "channel"):
            if key in body:
                value = body[key]
                if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 1):
                    raise ValueError(f"{key} must be a positive number.")
                clean[key] = value
        return clean

    def _ancestors(self, number):
        seen, stack = set(), [number]
        while stack:
            entry = self._find(stack.pop())
            for parent in (entry or {}).get("parents", []):
                if parent["number"] not in seen:
                    seen.add(parent["number"])
                    stack.append(parent["number"])
        return seen

    def _check_cycle(self, number, parents):
        for parent in parents:
            if parent["number"] == number:
                raise ValueError("An entry cannot be its own parent.")
            if number in self._ancestors(parent["number"]):
                raise ValueError(f"log#{parent['number']} already descends from log#{number}; that link would form a cycle.")

    @staticmethod
    def _actor(body):
        actor = body.get("actor", "") if isinstance(body, dict) else ""
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 40:
            raise ValueError("actor is required (at most 40 characters).")
        return actor.strip()

    # ---- views ----
    @staticmethod
    def summary(entry):
        return {
            key: entry[key] for key in (
                "number", "title", "project", "kind", "status", "evidence", "verdict", "direction", "tags",
                "summary", "parents", "author", "created_at", "updated_at", "rev", "issues", "thread", "channel",
            )
        } | {
            "counts": {
                "diagrams": len(entry["diagrams"]), "results": len(entry["results"]),
                "prior_art": len(entry["prior_art"]), "comments": len(entry["comments"]),
                "blocks": len(entry["blocks"]), "interventions": len(entry["interventions"]),
            },
            "teaser": next((d["source"][:1500] for d in entry["diagrams"] if d.get("format") == "mermaid" and d.get("source")), ""),
        }

    def list(self):
        with self.lock:
            return [self.summary(entry) for entry in self.entries]

    def get(self, number):
        with self.lock:
            entry = self._find(number)
            if entry is None:
                return None
            result = copy(entry)
            for parent in result["parents"]:
                other = self._find(parent["number"])
                if other:
                    parent.update(title=other["title"], kind=other["kind"])
            result["children"] = [
                {"number": other["number"], "relation": parent["relation"], "block": parent.get("block", ""),
                 "title": other["title"], "kind": other["kind"], "evidence": other["evidence"],
                 "verdict": other["verdict"]}
                for other in self.entries for parent in other["parents"] if parent["number"] == number
            ]
            return result

    # ---- writes ----
    def _supersede(self, parents, actor, by):
        for parent in parents:
            target = self._find(parent["number"])
            if parent["relation"] == "supersedes" and target and target["evidence"] != "superseded":
                target["history"].append({"at": now(), "actor": actor, "rev": target["rev"] + 1,
                                          "changed": ["evidence"], "previous": {"evidence": target["evidence"]},
                                          "note": f"superseded by log#{by}"})
                del target["history"][:-MAX_HISTORY]
                target["evidence"] = "superseded"
                target["rev"] += 1
                target["updated_at"] = now()

    def create(self, body, keys=None):
        with self.lock:
            clean = self._clean(body, creating=True, keys=keys)
            actor = self._actor(body)
            if len(self.entries) >= MAX_ENTRIES:
                raise ValueError("The research log is full.")
            stamp = now()
            entry = {
                "number": self.next_number,
                "title": clean["title"],
                "project": clean.get("project", ""),
                "kind": clean.get("kind", "method"),
                "status": clean.get("status", "done"),
                **{key: clean.get(key, copy(value)) for key, value in DEFAULTS.items()},
                "summary": clean.get("summary", ""),
                "body": clean.get("body", ""),
                "parents": clean.get("parents", []),
                "diagrams": clean.get("diagrams", []),
                "results": clean.get("results", []),
                "prior_art": clean.get("prior_art", []),
                "intervention_points": clean.get("intervention_points", []),
                "artifacts": clean.get("artifacts", []),
                "issues": clean.get("issues", []),
                "thread": clean.get("thread"),
                "channel": clean.get("channel"),
                "author": actor,
                "created_at": stamp,
                "updated_at": stamp,
                "rev": 1,
                "history": [{"at": stamp, "actor": actor, "rev": 1, "changed": ["created"], "previous": {}}],
                "comments": [],
            }
            self.entries.append(entry)
            self.next_number += 1
            self._supersede(entry["parents"], actor, entry["number"])
            self._save()
            return self.get(entry["number"])

    def update(self, number, body, keys=None):
        with self.lock:
            entry = self._find(number)
            if entry is None:
                return None
            rev = body.get("rev") if isinstance(body, dict) else None
            if rev is not None and rev != entry["rev"]:
                raise LogConflict("This entry changed since you opened it. Review the latest version.",
                                  self.summary(entry))
            clean = self._clean(body, creating=False, keys=keys, number=number)
            actor = self._actor(body)
            if "parents" in clean:
                self._check_cycle(number, clean["parents"])
            if "blocks" in clean or "interventions" in clean:
                kept = {b["id"] for b in clean.get("blocks", entry["blocks"])} | {
                    i["id"] for i in clean.get("interventions", entry["interventions"])}
                for other in self.entries:
                    for parent in other["parents"]:
                        if parent["number"] == number and parent.get("block") and parent["block"] not in kept:
                            raise ValueError(f"log#{other['number']} targets {parent['block']!r}; keep that id.")
            changed = {key: value for key, value in clean.items() if entry.get(key) != value}
            if not changed:
                return self.get(number)
            entry["history"].append({"at": now(), "actor": actor, "rev": entry["rev"] + 1,
                                     "changed": sorted(changed), "previous": {k: entry.get(k) for k in changed}})
            del entry["history"][:-MAX_HISTORY]
            entry.update(changed)
            entry["rev"] += 1
            entry["updated_at"] = now()
            if "parents" in changed:
                self._supersede(changed["parents"], actor, number)
            self._save()
            return self.get(number)

    def delete(self, number):
        with self.lock:
            entry = self._find(number)
            if entry is None:
                return False
            if any(p["number"] == number for other in self.entries for p in other["parents"]):
                raise ValueError(f"log#{number} has entries that build on it; remove those links first.")
            self.entries.remove(entry)
            self._save()
            return True

    def add_comment(self, number, body):
        with self.lock:
            entry = self._find(number)
            if entry is None:
                return None
            actor = self._actor(body)
            text = self._str(body.get("text"), "text", 10000, required=True)
            if len(entry["comments"]) >= MAX_COMMENTS:
                raise ValueError("The comment limit for this entry has been reached.")
            comment = {"id": self.next_comment, "author": actor, "text": text, "created_at": now()}
            self.next_comment += 1
            entry["comments"].append(comment)
            entry["updated_at"] = now()
            self._save()
            return comment

    def delete_comment(self, number, comment_id):
        with self.lock:
            entry = self._find(number)
            comment = next((c for c in (entry or {}).get("comments", []) if c["id"] == comment_id), None)
            if comment is None:
                return False
            entry["comments"].remove(comment)
            self._save()
            return True

    # ---- agent reports ----
    def apply_agent_report(self, text, actor, thread=None, project="", channel=None):
        """Apply every log-json entry in an agent reply. Returns (applied, errors) messages."""
        entries, errors = parse_log_blocks(text)
        applied, keys = [], {}
        with self.lock:
            for index, item in enumerate(entries, 1):
                label = f"entry {index}"
                try:
                    body = {key: item[key] for key in EDITABLE if key in item}
                    if "body" not in body and "body_md" in item:
                        body["body"] = item["body_md"]
                    body["actor"] = actor
                    number = item.get("number")
                    if number is not None:
                        number = self._ref(number)
                        if self.update(number, body, keys) is None:
                            raise ValueError(f"log#{number} does not exist.")
                        applied.append(f"updated log#{number}")
                    else:
                        body.setdefault("project", project)
                        if thread is not None:
                            body.setdefault("thread", thread)
                            body.setdefault("channel", channel)
                        number = self.create(body, keys)["number"]
                        applied.append(f"created log#{number}")
                    key = item.get("key")
                    if isinstance(key, str) and key:
                        keys[key] = number
                except ValueError as error:
                    errors.append(f"{label} ({str(item.get('title', ''))[:60]!r}): {error}")
        return applied, errors

    def set_cursor(self, value):
        with self.lock:
            if value != self.agent_cursor:
                self.agent_cursor = value
                self._save()
