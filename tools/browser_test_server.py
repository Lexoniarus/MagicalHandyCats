"""CI-only static server with isolated, switchable sealed update fixtures."""

from __future__ import annotations

import argparse
import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socket import socket
from threading import Lock
from typing import Any
from urllib.parse import unquote, urlsplit

CASE_PATH = re.compile(r"/__update_fixture__/([a-z0-9-]{1,100})/(control|app/.*)")


class FixtureServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], directory: Path) -> None:
        self.directory = directory.resolve()
        self.versions: dict[str, str] = {}
        self.fixture_lock = Lock()
        super().__init__(address, FixtureHandler)


class FixtureHandler(SimpleHTTPRequestHandler):
    def __init__(
        self, request: socket, client_address: tuple[str, int], server: FixtureServer,
    ) -> None:
        self.fixture_server = server
        super().__init__(
            request, client_address, server, directory=str(server.directory),
        )

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, payload: dict[str, Any]) -> None:
        contents = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(contents)))
        self.end_headers()
        self.wfile.write(contents)

    def do_POST(self) -> None:
        match = CASE_PATH.fullmatch(urlsplit(self.path).path)
        if match is None or match[2] != "control":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size < 1024:
                raise ValueError("Invalid fixture request size")
            payload = json.loads(self.rfile.read(size))
            version = payload["version"]
            if version not in ("A", "B", "legacy", "corrupt-B"):
                raise ValueError("Unknown fixture version")
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        with self.fixture_server.fixture_lock:
            self.fixture_server.versions[match[1]] = version
        identity_path = (self.fixture_server.directory
                         / "update-fixtures/identities.json")
        identities = json.loads(identity_path.read_text())
        self._json({"version": version, "identities": identities})

    def do_GET(self) -> None:
        match = CASE_PATH.fullmatch(urlsplit(self.path).path)
        if match is not None and match[2] == "app/uncooperative.html":
            contents = b"<!doctype html><title>Uncooperative scoped client</title>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(contents)))
            self.end_headers()
            self.wfile.write(contents)
            return
        if match is not None and match[2].startswith("app/"):
            with self.fixture_server.fixture_lock:
                version = self.fixture_server.versions.get(match[1], "A")
            if version == "corrupt-B" and match[2] == "app/python/cat.zip":
                contents = b"CI fixture: deliberately corrupt sealed Python archive"
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(contents)))
                self.end_headers()
                self.wfile.write(contents)
                return
        super().do_GET()

    def translate_path(self, path: str) -> str:
        match = CASE_PATH.fullmatch(urlsplit(path).path)
        if match is not None and match[2].startswith("app/"):
            with self.fixture_server.fixture_lock:
                version = self.fixture_server.versions.get(match[1], "A")
            root = (self.fixture_server.directory / "update-fixtures"
                    / version.removeprefix("corrupt-"))
            target = (root / unquote(match[2][4:])).resolve()
            if not target.is_relative_to(root.resolve()):
                return str(self.fixture_server.directory / "__invalid_fixture_path__")
            return str(target)
        # Distribution fixtures and downloaded purchased runtime material must
        # never become a directory-browsable second publication endpoint.
        translated = Path(super().translate_path(path)).resolve()
        relative = translated.relative_to(self.fixture_server.directory)
        if relative.parts and relative.parts[0] in ("update-fixtures", "download"):
            return str(self.fixture_server.directory / "__private_fixture_path__")
        return str(translated)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args()
    with FixtureServer(("127.0.0.1", args.port), args.directory) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
