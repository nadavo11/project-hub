"""Minimal stdlib Agent Client Protocol (ACP) client: newline-delimited JSON-RPC 2.0 over a child's stdio.

One `ACPClient` owns one agent process (its own process group). A reader thread correlates responses with
requests, delivers notifications in order, and runs agent->client requests on worker threads so a handler
may block (for example while waiting for an operator's approval) without stalling the stream.
"""

from collections import deque
import itertools
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import time


METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603
MAX_LINE = 32 * 1024 * 1024
SECRET_PATTERNS = (
    re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,})"),
    re.compile(r"\b(github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"(?i)(\"(?:access_?token|refresh_?token|api_?key|password|secret|authorization)\"\s*:\s*\")[^\"]+"),
)


class ACPError(Exception):
    def __init__(self, message, code=INTERNAL_ERROR, data=None):
        super().__init__(message)
        self.code = code
        self.data = data


class ACPClosed(ACPError):
    pass


class ACPTimeout(ACPError):
    pass


class _Pending:
    __slots__ = ("event", "result", "error", "method", "callbacks")

    def __init__(self, method):
        self.event = threading.Event()
        self.result = None
        self.error = None
        self.method = method
        self.callbacks = []

    def done(self):
        return self.event.is_set()

    def wait(self, timeout=None):
        if not self.event.wait(timeout):
            raise ACPTimeout(f"{self.method} timed out after {timeout:.0f} s.", code=-32000)
        if self.error is not None:
            raise self.error
        return self.result


class ProtocolLog:
    """Size-capped, redacted protocol trace (one rotation) for debugging a host."""

    def __init__(self, path, redact=(), max_bytes=4_000_000):
        self.path = Path(path)
        self.redact = [value for value in redact if value]
        self.max_bytes = max_bytes
        self.lock = threading.Lock()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

    def scrub(self, text):
        for value in self.redact:
            text = text.replace(value, "[redacted]")
        for pattern in SECRET_PATTERNS:
            text = pattern.sub(lambda m: (m.group(1) if m.lastindex and m.group(0) != m.group(1) else "") + "[redacted]", text)
        return text

    def write(self, direction, text):
        line = f"{time.strftime('%H:%M:%S')} {direction} {self.scrub(text)[:20000]}\n"
        with self.lock:
            try:
                if self.path.exists() and self.path.stat().st_size > self.max_bytes:
                    os.replace(self.path, self.path.with_suffix(self.path.suffix + ".1"))
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as stream:
                    stream.write(line)
            except OSError:
                pass


class ACPClient:
    def __init__(self, command, cwd, env=None, on_notification=None, on_request=None, on_exit=None,
                 log_path=None, redact=(), stderr_lines=200):
        self.command = list(command)
        self.cwd = str(cwd)
        self.env = env
        self.on_notification = on_notification
        self.on_request = on_request
        self.on_exit = on_exit
        self.log = ProtocolLog(log_path, redact) if log_path else None
        self.stderr = deque(maxlen=stderr_lines)
        self.process = None
        self._ids = itertools.count(1)
        self._pending = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._closed = threading.Event()
        self._threads = []

    # -- lifecycle -------------------------------------------------------------------------------
    def start(self):
        self.process = subprocess.Popen(
            self.command, cwd=self.cwd, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True, bufsize=0,
        )
        for target, name in ((self._read_stdout, "acp-stdout"), (self._read_stderr, "acp-stderr")):
            thread = threading.Thread(target=target, name=f"{name}-{self.process.pid}", daemon=True)
            thread.start()
            self._threads.append(thread)
        if self.log:
            self.log.write("##", f"started pid {self.process.pid}: {' '.join(self.command)} (cwd {self.cwd})")
        return self

    @property
    def pid(self):
        return self.process.pid if self.process else None

    @property
    def alive(self):
        return bool(self.process) and self.process.poll() is None and not self._closed.is_set()

    def stderr_tail(self, limit=2000):
        return "\n".join(self.stderr)[-limit:]

    def close(self, grace=3.0):
        """Close stdin, then SIGTERM and finally SIGKILL the whole process group."""
        process = self.process
        if not process:
            return
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout=min(grace, 1.0))
        except subprocess.TimeoutExpired:
            pass
        for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, 5)):
            try:
                os.killpg(process.pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            try:
                process.wait(timeout=wait)
                # The leader exited; keep signalling once so grandchildren (shells, MCP servers) die too.
                if sig == signal.SIGTERM:
                    continue
                break
            except subprocess.TimeoutExpired:
                continue
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        self._shutdown(ACPClosed("The agent process was stopped."))
        for stream in (process.stdout, process.stderr):
            try:
                stream.close()
            except (OSError, AttributeError):
                pass

    # -- outgoing ----------------------------------------------------------------------------------
    def _write(self, message):
        data = json.dumps(message, ensure_ascii=False)
        if self.log:
            self.log.write("->", data)
        with self._write_lock:
            if not self.alive:
                raise ACPClosed("The agent process is not running.")
            try:
                self.process.stdin.write(data.encode() + b"\n")
                self.process.stdin.flush()
            except (BrokenPipeError, OSError, ValueError) as error:
                raise ACPClosed("The agent process closed its input.") from error

    def request_async(self, method, params=None):
        ident = next(self._ids)
        pending = _Pending(method)
        with self._lock:
            if self._closed.is_set():
                pending.error = ACPClosed("The agent process is not running.")
                pending.event.set()
                return pending
            self._pending[ident] = pending
        try:
            self._write({"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}})
        except ACPClosed as error:
            with self._lock:
                self._pending.pop(ident, None)
            pending.error = error
            pending.event.set()
        return pending

    def request(self, method, params=None, timeout=60):
        return self.request_async(method, params).wait(timeout)

    def notify(self, method, params=None):
        self._write({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def respond(self, ident, result=None, error=None):
        message = {"jsonrpc": "2.0", "id": ident}
        if error is not None:
            message["error"] = error
        else:
            message["result"] = result if result is not None else {}
        try:
            self._write(message)
        except ACPClosed:
            pass

    # -- incoming ----------------------------------------------------------------------------------
    def _read_stderr(self):
        stream = self.process.stderr
        try:
            for raw in iter(stream.readline, b""):
                text = raw.decode(errors="replace").rstrip()
                if text:
                    self.stderr.append(text[:2000])
                    if self.log:
                        self.log.write("!!", text)
        except (OSError, ValueError):
            pass

    def _read_stdout(self):
        stream = self.process.stdout
        try:
            while True:
                raw = stream.readline(MAX_LINE)
                if not raw:
                    break
                if not raw.endswith(b"\n") and len(raw) >= MAX_LINE:
                    # Drop an oversized frame and resynchronise at the next newline.
                    while raw and not raw.endswith(b"\n"):
                        raw = stream.readline(MAX_LINE)
                    continue
                line = raw.decode(errors="replace").strip()
                if not line:
                    continue
                if self.log:
                    self.log.write("<-", line)
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    try:
                        self._dispatch(message)
                    except Exception as error:  # one malformed frame must not kill the reader
                        if self.log:
                            self.log.write("!!", f"dropped frame: {type(error).__name__}: {error}")
        except (OSError, ValueError):
            pass
        code = self.process.poll()
        self._shutdown(ACPClosed(f"The agent process exited (code {code})." if code is not None
                                 else "The agent process closed its output."))

    def _dispatch(self, message):
        method = message.get("method")
        ident = message.get("id")
        if ident is not None and (isinstance(ident, bool) or not isinstance(ident, (str, int))):
            return
        if method is None and ident is not None:
            with self._lock:
                pending = self._pending.pop(ident, None)
            if pending is None:
                return
            if "error" in message:
                error = message.get("error") or {}
                pending.error = ACPError(str(error.get("message") or "Agent error"),
                                         error.get("code", INTERNAL_ERROR), error.get("data"))
            else:
                pending.result = message.get("result")
            pending.event.set()
            return
        if not isinstance(method, str):
            return
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if ident is None:
            if self.on_notification:
                try:
                    self.on_notification(method, params)
                except Exception as error:  # a handler bug must never kill the stream
                    if self.log:
                        self.log.write("!!", f"notification handler failed: {type(error).__name__}: {error}")
            return
        threading.Thread(target=self._serve_request, args=(ident, method, params),
                         name=f"acp-request-{ident}", daemon=True).start()

    def _serve_request(self, ident, method, params):
        if not self.on_request:
            self.respond(ident, error={"code": METHOD_NOT_FOUND, "message": f"{method} is not supported."})
            return
        try:
            result = self.on_request(method, params)
        except ACPError as error:
            self.respond(ident, error={"code": error.code, "message": str(error)})
            return
        except Exception as error:
            self.respond(ident, error={"code": INTERNAL_ERROR, "message": f"Client error: {type(error).__name__}"})
            return
        self.respond(ident, result)

    def _shutdown(self, error):
        if self._closed.is_set():
            return
        self._closed.set()
        with self._lock:
            pending, self._pending = list(self._pending.values()), {}
        for item in pending:
            item.error = error
            item.event.set()
        if self.log:
            self.log.write("##", str(error))
        if self.on_exit:
            try:
                self.on_exit(error)
            except Exception:
                pass
