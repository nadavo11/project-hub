"""Agent waiters: validate, describe and evaluate watches that wake a thread later.

Evaluation is cheap, local and model-free (clock, PID liveness, file stat/tail).
"""

import hashlib
import json
import os
from pathlib import Path
import re
import socket
import time


HUB_WATCH_BLOCK = re.compile(r"```hub-watch\s*(\{.*?\})\s*```", re.S)
KINDS = ("timer", "exit", "log", "file", "stall", "port")
MAX_PER_TURN = 5
MAX_ARMED_PER_THREAD = 10
MAX_WAKES_PER_THREAD = 20
DEFAULT_MAX_SECONDS = 6 * 3600
LIMIT_SECONDS = 24 * 3600
TAIL_LINES = 50
TAIL_BYTES = 65536


def duration(seconds):
    seconds = int(seconds)
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{seconds / 3600:.1f} h".replace(".0 h", " h")


def specs_in(response):
    """Return (specs, error) from the last hub-watch block of an agent reply."""
    matches = HUB_WATCH_BLOCK.findall(response or "")
    if not matches:
        return [], ""
    try:
        data = json.loads(matches[-1])
    except ValueError:
        return [], "The hub-watch block is not valid JSON."
    specs = data.get("watches") if isinstance(data, dict) else None
    if not isinstance(specs, list):
        return [], 'The hub-watch block needs a "watches" list.'
    return specs, ""


def _number(spec, name, low, high, default=None):
    value = spec.get(name, default)
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{name} must be a number from {low} to {high}.")
    return value


def _path(spec):
    value = spec.get("path")
    if not isinstance(value, str) or not value.strip() or len(value) > 500 or "\0" in value:
        raise ValueError("path must be a file path.")
    return str(Path(value).expanduser().absolute())


def build(spec, now):
    """Validate one spec; returns kind, params, expiry, plain-language description and dedupe key."""
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise ValueError("kind must be one of: " + ", ".join(KINDS) + ".")
    kind = spec["kind"]
    note = str(spec.get("note") or "")[:300]
    params = {"note": note}
    if type(spec.get("run")) is int:
        params["run"] = spec["run"]
    max_seconds = _number(spec, "max_seconds", 10, LIMIT_SECONDS, DEFAULT_MAX_SECONDS)
    expires = now + max_seconds
    if kind == "timer":
        seconds = _number(spec, "seconds", 10, LIMIT_SECONDS)
        expires = now + seconds
        params["seconds"] = seconds
        text = f"wakes the agent in {duration(seconds)}"
    elif kind == "exit":
        pid = _number(spec, "pid", 2, 4194304)
        params["pid"] = int(pid)
        if spec.get("status_file"):
            params["status_file"] = _path({"path": spec["status_file"]})
        if spec.get("log"):
            params["log"] = _path({"path": spec["log"]})
        text = f"wakes the agent when process {int(pid)} exits"
    elif kind == "file":
        params["path"] = _path(spec)
        text = f"wakes the agent when {params['path']} exists"
    elif kind == "log":
        needle = spec.get("contains")
        if not isinstance(needle, str) or not needle or len(needle) > 200:
            raise ValueError("contains must be 1 to 200 characters.")
        params.update(path=_path(spec), contains=needle)
        text = f"wakes the agent when \"{needle}\" appears in {params['path']}"
    elif kind == "port":
        params["port"] = int(_number(spec, "port", 1, 65535))
        text = f"wakes the agent when 127.0.0.1:{params['port']} accepts connections"
    else:
        seconds = _number(spec, "seconds", 30, LIMIT_SECONDS)
        params.update(path=_path(spec), seconds=seconds)
        text = f"wakes the agent if {params['path']} gets no new output for {duration(seconds)}"
    key = hashlib.sha1(json.dumps([kind, {k: v for k, v in params.items() if k != "note"}],
                                  sort_keys=True).encode()).hexdigest()
    return {"kind": kind, "params": params, "expires": expires, "key": key,
            "description": f"{text}. Gives up after {duration(expires - now)}"}


def tail(path, offset=0):
    """Last lines written to a file, starting no earlier than offset."""
    try:
        with open(path, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            start = max(offset if offset <= size else 0, size - TAIL_BYTES)
            stream.seek(start)
            data = stream.read(TAIL_BYTES)
    except OSError:
        return ""
    return "\n".join(data.decode(errors="replace").splitlines()[-TAIL_LINES:])


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        # A zombie has exited even though its PID still exists.
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def arm_state(kind, params):
    """Initial per-watch state captured when the watch is armed."""
    if kind == "log":
        try:
            return {"offset": os.stat(params["path"]).st_size}
        except OSError:
            return {"offset": 0}
    return {}


def evaluate(watch, now):
    """Return None while waiting, else (reason, evidence) for a firing or expiring watch."""
    kind, params = watch["kind"], watch["params"]
    state = watch["state_data"]
    if kind == "timer":
        if now >= watch["expires"]:
            return f"the {duration(params['seconds'])} timer elapsed", ""
        return None
    if kind == "exit":
        if not pid_alive(params["pid"]):
            code = ""
            if params.get("status_file"):
                code = tail(params["status_file"]).strip()[:200]
            output = tail(params["log"]) if params.get("log") else ""
            evidence = (f"exit status: {code}\n" if code else "") + output
            if code and code != "0":
                return f"process {params['pid']} exited with a non-zero status ({code}) - likely a crash", evidence
            return f"process {params['pid']} exited" + (f" with status {code}" if code else " (exit code unknown)"), evidence
    elif kind == "file":
        if os.path.exists(params["path"]):
            return f"{params['path']} now exists", tail(params["path"])
    elif kind == "port":
        try:
            socket.create_connection(("127.0.0.1", params["port"]), timeout=0.5).close()
            return f"127.0.0.1:{params['port']} is accepting connections", ""
        except OSError:
            pass
    elif kind == "log":
        text = tail(params["path"], state.get("offset", 0))
        try:
            size = os.stat(params["path"]).st_size
        except OSError:
            size = 0
        if params["contains"] in text:
            return f"\"{params['contains']}\" appeared in {params['path']}", text
        state["offset"] = size
    elif kind == "stall":
        try:
            idle = now - os.stat(params["path"]).st_mtime
        except OSError:
            idle = None
        if idle is not None and idle >= params["seconds"]:
            return f"{params['path']} has had no new output for {duration(idle)} (possible stall or hang)", tail(params["path"])
    if now >= watch["expires"]:
        return f"the watch timed out after {duration(watch['expires'] - watch['created'])} without its condition being met", ""
    return None
