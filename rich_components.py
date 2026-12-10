"""Validate ProjectHub rich-component fences in agent markdown (stdlib only).

Mirrors the validator in static/rich.js; both read static/rich-schema.json, the single source of truth.

    python3 rich_components.py reply.md [--json]      # '-' reads stdin; exit 1 when a block is invalid
"""

import json
import math
import re
import sys
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent / "static" / "rich-schema.json"
MAX_ERRORS = 20
_FENCE = re.compile(r"^```")
_schema_cache = None


def load_schema():
    global _schema_cache
    if _schema_cache is None:
        _schema_cache = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return _schema_cache


def types():
    return list(load_schema()["components"])


def _type_name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _is(value, kind):
    if kind == "integer":
        return _type_name(value) == "number" and float(value).is_integer()
    return _type_name(value) == kind


def _join(path, key):
    return f"{path}.{key}" if path else str(key)


class _Validator:
    def __init__(self, schema, depth=0):
        self.schema = schema
        self.errors = []
        self.depth = depth

    def err(self, path, message):
        self.errors.append(f"{path}: {message}" if path else message)

    def resolve(self, node):
        while "$ref" in node:
            target = self.schema
            for part in node["$ref"].lstrip("#/").split("/"):
                target = target[part]
            node = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        return node

    def check(self, value, node, path):
        node = self.resolve(node)
        if "anyOf" in node:
            branches = [self.resolve(b) for b in node["anyOf"]]
            for branch in branches:
                kinds = branch.get("type")
                kinds = [kinds] if isinstance(kinds, str) else kinds or []
                if any(_is(value, k) for k in kinds):
                    self.check(value, branch, path)
                    return
            allowed = []
            for branch in branches:
                kinds = branch.get("type")
                for k in [kinds] if isinstance(kinds, str) else kinds or []:
                    if k not in allowed:
                        allowed.append(k)
            self.err(path, f"expected {' or '.join(allowed)}, got {_type_name(value)}")
            return
        kinds = node.get("type")
        if kinds is not None:
            kinds = [kinds] if isinstance(kinds, str) else kinds
            if not any(_is(value, k) for k in kinds):
                self.err(path, f"expected {' or '.join(kinds)}, got {_type_name(value)}")
                return
        if "enum" in node and not any(type(value) is type(e) and value == e for e in node["enum"]):
            self.err(path, "must be one of: " + ", ".join(str(e) for e in node["enum"]))
            return
        kind = _type_name(value)
        if kind == "string":
            if "minLength" in node and len(value) < node["minLength"]:
                self.err(path, "must not be empty" if node["minLength"] == 1 else f"must be at least {node['minLength']} characters")
            if "maxLength" in node and len(value) > node["maxLength"]:
                self.err(path, f"must be at most {node['maxLength']} characters (got {len(value)})")
            if "pattern" in node and not re.search(node["pattern"], value, re.ASCII):
                self.err(path, "must look like " + node.get("patternHint", node["pattern"]))
            if node.get("markdown"):
                self.check_markdown(value, path)
        elif kind == "number":
            if "minimum" in node and value < node["minimum"]:
                self.err(path, f"must be >= {node['minimum']}")
            if "maximum" in node and value > node["maximum"]:
                self.err(path, f"must be <= {node['maximum']}")
        elif kind == "array":
            if "minItems" in node and len(value) < node["minItems"]:
                self.err(path, f"must have at least {node['minItems']} item{'s' if node['minItems'] != 1 else ''}")
            if "maxItems" in node and len(value) > node["maxItems"]:
                self.err(path, f"must have at most {node['maxItems']} items (got {len(value)})")
                return
            if "items" in node:
                for i, item in enumerate(value):
                    self.check(item, node["items"], f"{path}[{i}]")
                    if len(self.errors) > MAX_ERRORS:
                        return
            if node.get("latlon") and len(value) == 2 and all(_type_name(v) == "number" for v in value):
                if not -90 <= value[0] <= 90:
                    self.err(path, "latitude must be within [-90, 90]")
                if not -180 <= value[1] <= 180:
                    self.err(path, "longitude must be within [-180, 180]")
        elif kind == "object":
            self.check_object(value, node, path)

    def check_object(self, value, node, path):
        props = node.get("properties", {})
        for key in node.get("required", []):
            if key not in value:
                self.err(path, f'missing required field "{key}"')
        if "maxProperties" in node and len(value) > node["maxProperties"]:
            self.err(path, f"must have at most {node['maxProperties']} fields (got {len(value)})")
        extra = node.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                self.check(item, props[key], _join(path, key))
            elif extra is False:
                self.err(path, f'unknown field "{key}" (allowed: {", ".join(props)})')
            elif isinstance(extra, dict):
                self.check(item, extra, _join(path, key))
            if len(self.errors) > MAX_ERRORS:
                return
        for group in node.get("exactlyOne", []):
            present = [k for k in group if k in value]
            if not present:
                self.err(path, "provide one of: " + ", ".join(group))
            elif len(present) > 1:
                self.err(path, f"provide only one of: {', '.join(group)} (got {', '.join(present)})")
        for group in node.get("atLeastOne", []):
            if not any(k in value for k in group):
                self.err(path, "provide at least one of: " + ", ".join(group))
        for group in node.get("together", []):
            present = [k for k in group if k in value]
            if present and len(present) < len(group):
                self.err(path, f"provide {' and '.join(group)} together (missing {', '.join(k for k in group if k not in value)})")
        if "component" in node:
            self.check_component(value, node["component"], path)
        for group in node.get("atMostOne", []):
            present = [k for k in group if k in value]
            if len(present) > 1:
                self.err(path, f"provide at most one of: {', '.join(group)} (got {', '.join(present)})")
        for key, rules in node.get("onlyWith", {}).items():
            if key not in value:
                continue
            for other, allowed in rules.items():
                actual = value.get(other, self.resolve(props.get(other, {})).get("default"))
                if actual not in allowed:
                    self.err(path, f'"{key}" is only allowed when {other} is {" or ".join(allowed)}')
        refs = node.get("columnRefs")
        if refs:
            records = value.get(refs["records"])
            if isinstance(records, list) and records and all(isinstance(r, dict) for r in records):
                columns = []
                for record in records:
                    columns.extend(k for k in record if k not in columns)
                for field in refs["fields"]:
                    named = value.get(field)
                    for name in [named] if isinstance(named, str) else named if isinstance(named, list) else []:
                        if isinstance(name, str) and name not in columns:
                            self.err(_join(path, field), f'column "{name}" not found in {refs["records"]} (columns: {", ".join(columns)})')
        arity = node.get("rowArity")
        if arity:
            columns, rows = value.get(arity["columns"]), value.get(arity["rows"])
            if isinstance(rows, list):
                if isinstance(columns, list):
                    for i, row in enumerate(rows):
                        if isinstance(row, list) and len(row) != len(columns):
                            self.err(_join(path, f'{arity["rows"]}[{i}]'), f"has {len(row)} cell{'' if len(row) == 1 else 's'} but there are {len(columns)} columns")
                elif any(isinstance(row, list) for row in rows):
                    self.err(_join(path, arity["columns"]), "required when rows are arrays")


    def check_component(self, value, names, path):
        """A nested block: {type, spec} validated as that component, or {type: "mermaid", source}."""
        kind, spec, source = value.get(names["kind"]), names["spec"], names["source"]
        if not isinstance(kind, str):
            return
        if kind == "mermaid":
            if source not in value:
                self.err(path, f'missing required field "{source}" (mermaid blocks take the diagram text)')
            if spec in value:
                self.err(path, f'"{spec}" is not used by mermaid blocks; give "{source}"')
            return
        if source in value:
            self.err(path, f'"{source}" is only used by mermaid blocks; give "{spec}"')
        if spec not in value:
            self.err(path, f'missing required field "{spec}"')
        elif isinstance(value[spec], dict) and kind in self.schema["components"]:
            self.nested(value[spec], self.schema["components"][kind], _join(path, spec))

    def check_markdown(self, text, path):
        """Validate component fences inside a markdown string (tabs/details text)."""
        if self.depth >= MAX_DEPTH:
            return
        for index, (_, info, body, closed) in enumerate(f for f in fences(text) if f[1] in self.schema["components"]):
            if not closed:
                self.err(path, f"block {index + 1} ({info}): fence is not closed")
            for message in validate_spec(info, body, self.depth + 1):
                self.err(path, f"block {index + 1} ({info}): {message}")

    def nested(self, value, node, path):
        if self.depth >= MAX_DEPTH:
            self.err(path, "components are nested too deeply")
            return
        inner = _Validator(self.schema, self.depth + 1)
        inner.check(value, node, path)
        self.errors.extend(inner.errors)


MAX_DEPTH = 3


def _reject_constant(name):
    raise ValueError(f"{name} is not valid JSON")


def validate_spec(kind, spec, depth=0):
    """Validate one component. spec is the fence body (str) or an already-parsed object; returns a list of errors."""
    schema = load_schema()
    if kind not in schema["components"]:
        return [f'unknown component type "{kind}" (known: {", ".join(schema["components"])})']
    if isinstance(spec, str):
        size = len(spec.encode("utf-8"))
        limit = schema["limits"]["max_block_bytes"]
        if size > limit:
            return [f"spec is too large ({size} bytes; limit {limit}); put the data in a file and use source"]
        if not spec.strip():
            return ["empty block: expected a JSON object"]
        try:
            spec = json.loads(spec, parse_constant=_reject_constant)
        except json.JSONDecodeError as error:
            return [f"invalid JSON: {error.msg} (line {error.lineno}, column {error.colno})"]
        except ValueError as error:
            return [f"invalid JSON: {error}"]
    if isinstance(spec, float) and not math.isfinite(spec):
        return ["invalid JSON: non-finite number"]
    validator = _Validator(schema, depth)
    if not isinstance(spec, dict):
        validator.err("", f"expected a JSON object, got {_type_name(spec)}")
    else:
        validator.check(spec, schema["components"][kind], "")
    return validator.errors[:MAX_ERRORS]


def fences(markdown_text):
    """Yield (line, info, body, closed) for every fenced block, splitting lines exactly like static/markdown.js."""
    lines = str(markdown_text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        if _FENCE.match(lines[i]):
            start = i
            words = lines[i][3:].strip().split()
            info = words[0].lower() if words else ""
            body = []
            i += 1
            while i < len(lines) and not _FENCE.match(lines[i]):
                body.append(lines[i])
                i += 1
            closed = i < len(lines)
            yield start + 1, info, "\n".join(body), closed
        i += 1


# Diagram types rendered by the vendored Mermaid (flowchart/graph use the built-in renderer).
MERMAID_TYPES = {t.lower() for t in (
    "sequenceDiagram", "classDiagram", "classDiagram-v2", "stateDiagram", "stateDiagram-v2", "erDiagram", "gantt", "pie",
    "journey", "gitGraph", "mindmap", "timeline", "quadrantChart", "xychart-beta", "xychart", "sankey-beta", "sankey",
    "block-beta", "block", "packet-beta", "packet", "architecture-beta", "kanban", "requirementDiagram", "C4Context",
    "C4Container", "C4Component", "C4Dynamic", "C4Deployment", "radar-beta", "treemap-beta")}


def _mermaid_warnings(source):
    lines = [l.strip() for l in re.sub(r"%%.*$", "", source, flags=re.M).split("\n") if l.strip()]
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1:]  # YAML front matter (title, config)
    head = lines[0] if lines else ""
    if re.match(r"^(flowchart|graph)\b", head, re.I):
        return []
    word = head.split()[0] if head else "(empty)"
    if word.startswith("%%{") or word.lower() in MERMAID_TYPES:
        return []
    return [f'unknown diagram type "{word}": expected one of flowchart, {", ".join(sorted(MERMAID_TYPES))}']


def validate(markdown_text):
    """Validate every rich fence (registered component types and mermaid) in a markdown reply.

    Returns [{index, line, type, ok, errors, warnings}] in document order; index counts only these blocks.
    """
    known = load_schema()["components"]
    results = []
    for line, info, body, closed in fences(markdown_text):
        if info != "mermaid" and info not in known:
            continue
        warnings = [] if closed else ["fence is not closed (add a line with ``` after the JSON)"]
        if info == "mermaid":
            errors = []
            warnings += _mermaid_warnings(body)
        else:
            errors = validate_spec(info, body)
        results.append({"index": len(results), "line": line, "type": info, "ok": not errors,
                        "errors": errors, "warnings": warnings})
    return results


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if not args:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    failed = False
    report = {}
    for name in args:
        text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
        results = validate(text)
        report[name] = results
        failed = failed or any(not r["ok"] for r in results)
        if as_json:
            continue
        if not results:
            print(f"{name}: no rich blocks")
        for r in results:
            state = "ok" if r["ok"] else "INVALID"
            print(f"{name}:{r['line']}: {r['type']} #{r['index']}: {state}")
            for e in r["errors"]:
                print(f"    error: {e}")
            for w in r["warnings"]:
                print(f"    warning: {w}")
    if as_json:
        print(json.dumps(report if len(args) > 1 else report[args[0]], indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
