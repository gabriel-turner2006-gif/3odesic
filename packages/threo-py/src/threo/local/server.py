"""The local web server: serves the 3odesic app, the graph file it edits, and a WebSocket to the
kernel. It listens on 127.0.0.1 only, and everything but the app's own files needs the session's
secret token, so other websites (and other people on the network) can't run code through it.
Requests must also name this server in ``Host`` (against DNS rebinding) and, when the browser
says where they come from, come from its own page (``Origin``).
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import queue
import secrets
import socket
import struct
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from . import websocket as ws
from .files import FileError, Workspace
from .session import Host, encode_json, log

MAX_BODY = 64 * 1024 * 1024

TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".woff2": "font/woff2",
    ".wasm": "application/wasm",
}

NOT_BUILT = b"""<!doctype html><meta charset="utf-8"><title>threo</title>
<body style="font:16px system-ui;margin:3em">
<h1>The 3odesic app isn't built in this copy of threo</h1>
<p>In the 3odesic repository, run <code>pnpm build:local</code>, then start <code>threo</code> again.
Copies of threo installed from PyPI include the app.</p>
"""


class Socket:
    """One page's WebSocket. Frames are written by their own thread, so the kernel never waits
    on the network and is never interrupted halfway through a frame."""

    def __init__(self, handler: BaseHTTPRequestHandler) -> None:
        self._wfile = handler.wfile
        self._sock: socket.socket = handler.connection
        self._q: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        self.closed = False
        self._thread = threading.Thread(target=self._write, name="threo-ws-writer", daemon=True)
        self._thread.start()

    def send_json(self, msg: dict) -> None:
        self._put(ws.encode_frame(ws.TEXT, encode_json(msg)))

    def send_update(self, text: str, bufs: list[bytes]) -> None:
        """An update with its arrays: [header length, sizes length] (u32 LE), the update JSON,
        the JSON list of array sizes, then the arrays' bytes."""
        header = text.encode("utf-8")
        sizes = json.dumps([len(b) for b in bufs]).encode("ascii")
        payload = b"".join([struct.pack("<II", len(header), len(sizes)), header, sizes, *bufs])
        self._put(ws.encode_frame(ws.BINARY, payload))

    def send_raw(self, frame: bytes) -> None:
        self._put(frame)

    def close(self, code: int = 1000, reason: str = "") -> None:
        if not self.closed:
            self._put(ws.encode_frame(ws.CLOSE, ws.close_payload(code, reason)))
            self._q.put(None)
            self.closed = True

    def _put(self, frame: bytes) -> None:
        if not self.closed:
            self._q.put(frame)

    def _write(self) -> None:
        while True:
            frame = self._q.get()
            if frame is None:
                break
            try:
                self._wfile.write(frame)
            except OSError:
                break
        self.closed = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host: Host, workspace: Workspace, app_dir: Path, port: int = 0, token: str | None = None):
        self.host = host
        self.workspace = workspace
        self.app_dir = app_dir
        self.token = token or secrets.token_urlsafe(24)
        self.files_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.port = self.server_address[1]
        names = (f"127.0.0.1:{self.port}", f"localhost:{self.port}")
        self.hosts = set(names)
        self.origins = {f"http://{n}" for n in names}
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?token={self.token}"

    def start(self) -> None:
        self._thread = threading.Thread(target=self.serve_forever, name="threo-server", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    server: LocalServer
    protocol_version = "HTTP/1.1"
    server_version = "threo"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - the base class's name
        pass  # quiet: the terminal shows only what matters

    # -- checks ---------------------------------------------------------------------------------

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in self.server.hosts

    def _authorized(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is not None and origin not in self.server.origins:
            return False
        token = self.headers.get("X-Threo-Token") or parse_qs(urlsplit(self.path).query).get("token", [""])[0]
        return hmac.compare_digest(token.encode(), self.server.token.encode())

    # -- responses --------------------------------------------------------------------------------

    def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        # the address holds the token: never pass it on to other sites
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, value: Any, status: int = 200) -> None:
        self._send(status, encode_json(value), "application/json", {"Cache-Control": "no-store"})

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message}, status)

    def _body(self) -> bytes | None:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            self._error(413, "too large")
            return None
        return self.rfile.read(n) if n else b""

    # -- routes ---------------------------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        if not self._host_ok():
            return self._error(403, "unknown host")
        path = urlsplit(self.path).path
        if path == "/ws":
            return self._websocket()
        if path.startswith("/api/"):
            if not self._authorized():
                return self._error(403, "not allowed")
            ws_ = self.server.workspace
            try:
                with self.server.files_lock:
                    if path == "/api/doc":
                        return self._json(ws_.info())
                    if path == "/api/files":
                        return self._json({"folder": str(ws_.folder), "files": ws_.files()})
            except FileError as e:
                return self._error(400, str(e))
            return self._error(404, "not found")
        self._static(path)

    do_HEAD = do_GET

    def do_PUT(self) -> None:  # noqa: N802
        self._api_write()

    def do_POST(self) -> None:  # noqa: N802
        self._api_write()

    def _api_write(self) -> None:
        if not self._host_ok():
            return self._error(403, "unknown host")
        if not self._authorized():
            return self._error(403, "not allowed")
        body = self._body()
        if body is None:
            return
        path = urlsplit(self.path).path
        ws_ = self.server.workspace
        try:
            with self.server.files_lock:
                if path == "/api/doc" and self.command == "PUT":
                    return self._json(ws_.save(body))
                args = json.loads(body or b"{}")
                if not isinstance(args, dict):
                    raise FileError("bad request")
                if path == "/api/open" and self.command == "POST":
                    info = ws_.open(str(args.get("name", "")))
                    log(f"Now editing {info['name']}")
                    return self._json(info)
                if path == "/api/new" and self.command == "POST":
                    return self._json(ws_.new(str(args.get("stem", "") or "untitled")))
        except FileError as e:
            return self._error(400, str(e))
        except ValueError:
            return self._error(400, "bad request")
        self._error(404, "not found")

    def _static(self, path: str) -> None:
        root = self.server.app_dir
        index = root / "index.html"
        if not index.is_file():
            return self._send(503, NOT_BUILT, TYPES[".html"], {"Cache-Control": "no-store"})
        if path in ("", "/", "/index.html"):
            target = index
        else:
            target = (root / unquote(path).lstrip("/")).resolve()
            if root.resolve() not in target.parents:  # no ../ out of the app's folder
                return self._error(404, "not found")
        if not target.is_file():
            return self._error(404, "not found")
        ctype = TYPES.get(target.suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        cache = "public, max-age=31536000, immutable" if "/assets/" in path else "no-cache"
        self._send(200, target.read_bytes(), ctype, {"Cache-Control": cache})

    def _websocket(self) -> None:
        h = self.headers
        if not self._authorized():
            return self._error(403, "not allowed")
        key = h.get("Sec-WebSocket-Key")
        if h.get("Upgrade", "").lower() != "websocket" or not key or h.get("Sec-WebSocket-Version") != "13":
            return self._error(400, "expected a WebSocket")
        self.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws.accept_key(key))
        self.end_headers()
        self.close_connection = True
        conn = Socket(self)
        host = self.server.host
        reader = ws.FrameReader(self.rfile)
        try:
            while True:
                op, data = reader.next_message()
                if op == ws.CLOSE:
                    break
                if op == ws.PING:
                    conn.send_raw(ws.encode_frame(ws.PONG, data))
                elif op == ws.TEXT:
                    try:
                        msg = json.loads(data)
                    except ValueError:
                        continue
                    if not isinstance(msg, dict):
                        continue
                    kind = msg.get("type")
                    if kind == "init":
                        host.connected(conn, msg.get("seed"))
                    elif kind == "interrupt":
                        host.interrupt(conn)
                    else:
                        host.received(conn, msg)
        except (ws.ConnectionClosed, ws.ProtocolError, OSError):
            pass
        finally:
            conn.close()
            host.disconnected(conn)
