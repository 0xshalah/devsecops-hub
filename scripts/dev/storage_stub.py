#!/usr/bin/env python3
"""Minimal local InsForge Private Storage HTTP stub for DR drills and tests.

Implements only the endpoints used by `InsforgeStorageAdapter`:
  PUT    /api/storage/buckets/<bucket>/objects/<key>
  GET    /api/storage/buckets/<bucket>/objects/<key>
  DELETE /api/storage/buckets/<bucket>/objects/<key>
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import unquote

_OBJECT_PATH_RE = re.compile(r"^/api/storage/buckets/([^/]+)/objects/(.+)$")


def _safe_target(root: Path, bucket: str, key: str) -> Path | None:
    clean_bucket = bucket.replace("\\", "/").strip("/")
    clean_key = key.replace("\\", "/").lstrip("/")
    if not clean_bucket or not clean_key:
        return None
    if ".." in clean_bucket.split("/") or ".." in clean_key.split("/"):
        return None
    candidate = (root / clean_bucket / clean_key).resolve()
    root_resolved = root.resolve()
    if root_resolved != candidate and root_resolved not in candidate.parents:
        return None
    return candidate


def _make_handler(root: Path, service_key: str):
    class StorageStubHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _authorized(self) -> bool:
            if not service_key:
                return True
            auth = (self.headers.get("Authorization") or "").strip()
            apikey = (self.headers.get("apikey") or "").strip()
            return auth == f"Bearer {service_key}" or apikey == service_key

        def _resolve_object(self) -> Path | None:
            path = unquote(self.path.split("?", 1)[0])
            match = _OBJECT_PATH_RE.fullmatch(path)
            if not match:
                self.send_error(404, "Not found")
                return None
            target = _safe_target(root, match.group(1), match.group(2))
            if target is None:
                self.send_error(400, "Invalid storage key")
                return None
            return target

        def do_PUT(self) -> None:  # noqa: N802
            if not self._authorized():
                self.send_error(401, "Unauthorized")
                return
            target = self._resolve_object()
            if target is None:
                return
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def do_GET(self) -> None:  # noqa: N802
            if not self._authorized():
                self.send_error(401, "Unauthorized")
                return
            target = self._resolve_object()
            if target is None:
                return
            if not target.is_file():
                self.send_error(404, "Object not found")
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_DELETE(self) -> None:  # noqa: N802
            if not self._authorized():
                self.send_error(401, "Unauthorized")
                return
            target = self._resolve_object()
            if target is None:
                return
            if not target.is_file():
                self.send_error(404, "Object not found")
                return
            target.unlink()
            self.send_response(204)
            self.end_headers()

    return StorageStubHandler


def create_server(host: str, port: int, root: Path, service_key: str = "") -> ThreadingHTTPServer:
    root.mkdir(parents=True, exist_ok=True)
    return ThreadingHTTPServer((host, port), _make_handler(root, service_key))


def main() -> None:
    parser = argparse.ArgumentParser(description="Local InsForge object storage stub")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=19100)
    parser.add_argument("--root", required=True)
    parser.add_argument("--service-key", default="")
    args = parser.parse_args()
    server = create_server(args.host, args.port, Path(args.root), service_key=args.service_key)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
