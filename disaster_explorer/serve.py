"""Serve the explorer's public assets without exposing the Hub workspace."""

import argparse
import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import temporal
from browse import PROTOCOLS, catalog, permits

ROOT = Path(__file__).resolve().parent
DATASETS = tuple(PROTOCOLS)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.serve(head=False)

    def do_HEAD(self):
        self.serve(head=True)

    def serve(self, head):
        path = unquote(urlsplit(self.path).path)
        if path == "/api/health" or path in {f"/api/browse/{d}" for d in DATASETS}:
            try:
                data = ({"status": "ok", "app": "disaster-explorer"} if path == "/api/health"
                        else catalog(ROOT, path.rsplit("/", 1)[1])[0])
            except (OSError, ValueError, KeyError, TypeError):
                return self.send_error(503, "Verified split catalog unavailable")
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)
            return
        if path == "/api/temporal" or re.fullmatch(r"/api/temporal/[a-z0-9-]+", path):
            try:
                data = (temporal.summaries(ROOT) if path == "/api/temporal"
                        else temporal.load(ROOT, path.rsplit("/", 1)[1])[0])
            except (OSError, ValueError, KeyError, TypeError):
                return self.send_error(404)
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)
            return
        parts = path.strip("/").split("/") if path.strip("/") else ["index.html"]
        if any(not s or s.startswith(".") or "\\" in s or "\0" in s for s in parts):
            return self.send_error(404)
        if parts[0] == "data" and len(parts) > 2 and parts[1] == "temporal":
            try:
                if not temporal.permits(parts[3:], temporal.load(ROOT, parts[2])[1]):
                    return self.send_error(404)
            except (OSError, ValueError, KeyError, TypeError):
                return self.send_error(404)
            root, parts = ROOT / "data" / "temporal" / parts[2], parts[3:]
        elif parts[0] == "data":
            if len(parts) < 3 or parts[1] not in DATASETS:
                return self.send_error(404)
            dataset = parts[1]
            root, parts = ROOT / "data" / dataset, parts[2:]
            try:
                if not permits(dataset, parts, catalog(ROOT, dataset)[1]):
                    return self.send_error(404)
            except (OSError, ValueError, KeyError, TypeError):
                return self.send_error(503, "Verified split catalog unavailable")
        else:
            root = ROOT / "static"
        asset = root.joinpath(*parts).resolve()
        if asset != root.joinpath(*parts) or not asset.is_file():
            return self.send_error(404)
        with asset.open("rb") as source:
            size = os.fstat(source.fileno()).st_size
            start, end = 0, size - 1
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                if match and any(match.groups()):
                    lo, hi = match.groups()
                    start = int(lo) if lo else max(0, size - int(hi))
                    end = min(int(hi), end) if lo and hi else end
                if not match or not any(match.groups()) or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", mimetypes.guess_type(asset)[0] or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            remaining = end - start + 1
            self.send_header("Content-Length", str(remaining))
            self.end_headers()
            if not head:
                source.seek(start)
                try:
                    while remaining > 0:
                        chunk = source.read(min(remaining, 256 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8796)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
