"""Mask credentials before hub transcripts are persisted.

The agent store routes every INSERT/UPDATE through ``RedactingConnection`` so tokens pasted into chat, task text
or tool output never reach ``agents.sqlite3`` (and therefore the agent prompt or runtime transcripts built from it).
Set ``HUB_REDACT_SECRETS=0`` to disable.
"""
import os
import re
import sqlite3

PLACEHOLDER = "[REDACTED-SECRET]"
PATTERNS = [
    r"github_pat_[A-Za-z0-9_]{30,}",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    r"\bsk-ant-[A-Za-z0-9_\-]{20,}",
    r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}",
    r"\bhf_[A-Za-z0-9]{30,}",
    r"\bxox[abposr]-[A-Za-z0-9\-]{10,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bglpat-[A-Za-z0-9_\-]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----",
    r"(?<=://)[^/\s:@]+:[^/\s@]{8,}(?=@)",
]
SECRET = re.compile("|".join(f"(?:{p})" for p in PATTERNS))


def enabled():
    return os.environ.get("HUB_REDACT_SECRETS", "1").strip().lower() not in {"0", "off", "false", "no"}


def redact(text):
    if not isinstance(text, str) or not enabled():
        return text
    return SECRET.sub(PLACEHOLDER, text)


def _clean(params):
    if isinstance(params, dict):
        return {key: redact(value) for key, value in params.items()}
    if isinstance(params, (list, tuple)):
        return type(params)(redact(value) for value in params)
    return params


class RedactingConnection(sqlite3.Connection):
    def execute(self, sql, parameters=(), /):
        if parameters and sql.lstrip()[:6].upper() in {"INSERT", "UPDATE"}:
            parameters = _clean(parameters)
        return super().execute(sql, parameters)
