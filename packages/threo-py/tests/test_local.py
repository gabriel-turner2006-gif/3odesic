"""The ``threo`` command: its WebSocket, files, server checks, and a live session with the kernel."""

import io
import json
import socket
import struct
import threading
import time
import urllib.error
import urllib.request

import pytest

from threo.local import cli
from threo.local import websocket as ws
from threo.local.files import FileError, Workspace
from threo.local.server import LocalServer
from threo.local.session import Host

# -- the WebSocket ------------------------------------------------------------------------------


def test_accept_key_matches_the_rfc_example():
    assert ws.accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_frames_round_trip_with_fragments_and_a_ping_between_them():
    big = bytes(range(256)) * 300  # needs the 64-bit length
    first = bytearray(ws.encode_frame(ws.TEXT, b"hel", mask=True))
    first[0] &= 0x7F  # not the last fragment
    stream = b"".join([
        ws.encode_frame(ws.BINARY, big, mask=True),
        bytes(first),
        ws.encode_frame(ws.PING, b"?", mask=True),
        ws.encode_frame(ws.CONT, b"lo", mask=True),
    ])
    r = ws.FrameReader(io.BytesIO(stream))
    assert r.next_message() == (ws.BINARY, big)
    assert r.next_message() == (ws.PING, b"?")
    assert r.next_message() == (ws.TEXT, b"hello")
    with pytest.raises(ws.ConnectionClosed):
        r.next_message()


def test_unmasked_client_frames_are_refused():
    with pytest.raises(ws.ProtocolError):
        ws.FrameReader(io.BytesIO(ws.encode_frame(ws.TEXT, b"x"))).next_message()


# -- files ----------------------------------------------------------------------------------------

DOC = {"format": "3odesic", "version": 1, "title": "t", "seed": 1, "viewport": None,
       "settings": {"grid": True, "axes": True, "polar": False},
       "cells": [{"id": "a", "type": "code", "code": "x = 1"}]}


def test_new_graphs_and_scripts_never_overwrite_files(tmp_path):
    (tmp_path / "untitled.3o.json").write_text(json.dumps(DOC))
    (tmp_path / "script.py").write_text("a = 1\n\nb = a + 1\n")
    (tmp_path / "script.3o.json").write_text(json.dumps(DOC))
    w = Workspace(tmp_path)
    w.start(None)
    assert w.current.name == "untitled-2.3o.json" and not w.current.exists()
    w.start(tmp_path / "script.py")
    info = w.info()
    assert info["name"] == "script-2.3o.json" and info["source"] == "script.py"
    assert info["cells"] == ["a = 1", "b = a + 1"] and info["doc"] is None and not info["exists"]
    w.save(json.dumps(DOC).encode())
    assert json.loads((tmp_path / "script-2.3o.json").read_text())["cells"][0]["code"] == "x = 1"
    assert (tmp_path / "script.py").read_text() == "a = 1\n\nb = a + 1\n"
    info = w.info()
    assert info["exists"] and info["doc"]["title"] == "t" and info["cells"] is None
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]  # no temp files left


def test_saving_checks_the_document_and_opening_stays_in_the_folder(tmp_path):
    (tmp_path / "notes.txt").write_text("hi")
    (tmp_path / "bad.3o.json").write_text("{not json")
    w = Workspace(tmp_path)
    w.start(tmp_path / "g.3o.json")
    with pytest.raises(FileError):
        w.save(b'{"format": "something else"}')
    with pytest.raises(FileError):
        w.save(b"[1, 2")
    assert not (tmp_path / "g.3o.json").exists()
    for name in ["../g.3o.json", "/etc/passwd", ".hidden.3o.json", "missing.3o.json", "notes.txt", "bad.3o.json", ""]:
        with pytest.raises(FileError):
            w.open(name)
    w.save(json.dumps(DOC).encode())
    assert [f["name"] for f in w.files()] == ["bad.3o.json", "g.3o.json"]
    assert w.new("Neural network!")["name"] == "neural-network.3o.json"


def test_command_line_arguments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.make_workspace(None).current == tmp_path.resolve() / "untitled.3o.json"
    (tmp_path / "sub").mkdir()
    assert cli.make_workspace("sub").current.parent == (tmp_path / "sub").resolve()
    assert "once you change it" in cli.describe(cli.make_workspace("new.3o.json"))
    for bad in ["missing.py", "notes.txt", "nofolder/g.3o.json"]:
        with pytest.raises(FileError):
            cli.make_workspace(bad)
    assert cli.main(["missing.py"]) == 2


# -- the server and a live session ----------------------------------------------------------------


@pytest.fixture
def app_dir(tmp_path):
    d = tmp_path / "app"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><title>3odesic</title>")
    (d / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("secret")
    return d


def request(server, path, *, method="GET", body=None, token=True, headers=None):
    h = {"X-Threo-Token": server.token} if token else {}
    h.update(headers or {})
    req = urllib.request.Request(f"http://127.0.0.1:{server.port}{path}", data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_server_serves_the_app_and_guards_everything_else(tmp_path, app_dir):
    folder = tmp_path / "graphs"
    folder.mkdir()
    w = Workspace(folder)
    w.start(folder / "g.3o.json")
    server = LocalServer(Host(), w, app_dir)
    server.start()
    try:
        status, headers, body = request(server, "/", token=False)
        assert status == 200 and b"<title>3odesic</title>" in body and headers["Referrer-Policy"] == "no-referrer"
        status, headers, _ = request(server, "/assets/app.js", token=False)
        assert status == 200 and headers["Content-Type"].startswith("text/javascript")
        assert request(server, "/../secret.txt", token=False)[0] == 404
        assert request(server, "/%2e%2e/secret.txt", token=False)[0] == 404
        # the API needs the token, this server's own name, and (when sent) its own origin
        assert request(server, "/api/doc", token=False)[0] == 403
        assert request(server, "/api/doc", headers={"X-Threo-Token": "wrong"})[0] == 403
        assert request(server, "/api/doc", headers={"Host": f"evil.example:{server.port}"})[0] == 403
        assert request(server, "/api/doc", headers={"Origin": "https://evil.example"})[0] == 403
        assert request(server, "/ws", token=False)[0] == 403
        status, _, body = request(server, "/api/doc", headers={"Origin": f"http://localhost:{server.port}"})
        assert status == 200 and json.loads(body)["name"] == "g.3o.json"
        # saving, listing and switching files
        assert request(server, "/api/doc", method="PUT", body=b'{"nope": 1}')[0] == 400
        assert request(server, "/api/doc", method="PUT", body=json.dumps(DOC).encode())[0] == 200
        assert json.loads((folder / "g.3o.json").read_text())["title"] == "t"
        status, _, body = request(server, "/api/files")
        assert [f["name"] for f in json.loads(body)["files"]] == ["g.3o.json"]
        assert request(server, "/api/open", method="POST", body=b'{"name": "../secret.txt"}')[0] == 400
        status, _, body = request(server, "/api/new", method="POST", body=b'{"stem": "k-means"}')
        assert status == 200 and json.loads(body)["name"] == "k-means.3o.json"
    finally:
        server.stop()


class Client:
    """A WebSocket client for the tests, speaking the page's side of the protocol."""

    def __init__(self, server: LocalServer) -> None:
        self.sock = socket.create_connection(("127.0.0.1", server.port), timeout=20)
        self.sock.sendall(
            (f"GET /ws?token={server.token} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
             "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
             f"Origin: http://127.0.0.1:{server.port}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode()
        )
        self.stream = self.sock.makefile("rb")
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            head += self.stream.read(1)
        assert head.startswith(b"HTTP/1.1 101") and b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=" in head
        self.reader = ws.FrameReader(self.stream, expect_masked=False)
        self.results: dict = {}

    def send(self, msg: dict) -> None:
        self.sock.sendall(ws.encode_frame(ws.TEXT, json.dumps(msg).encode(), mask=True))

    def recv(self) -> dict:
        op, data = self.reader.next_message()
        if op == ws.BINARY:
            n, m = struct.unpack("<II", data[:8])
            update = json.loads(data[8:8 + n])
            sizes = json.loads(data[8 + n:8 + n + m])
            assert sum(sizes) == len(data) - 8 - n - m
            self.results.update(update["results"])
            return {"type": "update", "update": update}
        return json.loads(data)

    def until(self, test, limit: float = 15.0) -> dict:
        end = time.monotonic() + limit
        while time.monotonic() < end:
            m = self.recv()
            if test(m):
                return m
        raise AssertionError("timed out")


def test_a_live_session_runs_cells_and_stop_interrupts_runaway_code(tmp_path, app_dir):
    """The page's whole conversation with Python, with the kernel on the main thread as in the
    real command, so Stop arrives as a real interrupt."""
    w = Workspace(tmp_path)
    w.start(None)
    host = Host()
    server = LocalServer(host, w, app_dir)
    server.start()
    seen: dict = {}
    errors: list = []

    def page():
        try:
            c = Client(server)
            c.send({"type": "init", "seed": 7})
            ready = c.until(lambda m: m["type"] == "ready")
            seen["python"] = ready["python"]
            cells = [{"id": "a", "code": "P = threo.pointarray([1, 2, 3], [4, 5, 6])\nthreo.plot(P)", "kind": "code"}]
            c.send({"type": "msg", "msg": {"type": "sync", "cells": cells, "origin": "load", "seed": 7}})
            update = c.until(lambda m: m["type"] == "update" and c.results.get("a", {}).get("status") == "ok")
            seen["ops"] = [op["op"] for op in update["update"]["ops"]]
            c.until(lambda m: m["type"] == "idle")
            # runaway code, stopped from the page
            cells.append({"id": "b", "code": "n = 0\nwhile True:\n    n += 1", "kind": "code"})
            c.send({"type": "msg", "msg": {"type": "sync", "cells": cells, "origin": "explicit"}})
            c.until(lambda m: m["type"] == "busy")
            time.sleep(0.3)
            started = time.monotonic()
            c.send({"type": "interrupt"})
            c.until(lambda m: m["type"] == "idle")
            seen["stopped_in"] = time.monotonic() - started
            seen["b"] = c.results["b"]["status"]
            # the kernel still works afterwards, and answers calls
            c.send({"type": "call", "id": 1, "fn": "split", "args": ["x = 1\n\ny = 2\n"]})
            seen["split"] = json.loads(c.until(lambda m: m["type"] == "reply")["value"])
            # a second page takes over from the first
            c2 = Client(server)
            c2.send({"type": "init", "seed": 1})
            seen["first_told"] = c.until(lambda m: m["type"] == "replaced")["type"]
            c2.until(lambda m: m["type"] == "ready")
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
        finally:
            host.stop()

    threading.Thread(target=page, daemon=True).start()
    watchdog = threading.Timer(60, host.stop)
    watchdog.start()
    try:
        host.run()
    finally:
        watchdog.cancel()
        server.stop()
    if errors:
        raise errors[0]
    assert seen["python"].count(".") == 2
    assert "upsert" in seen["ops"]
    assert seen["b"] == "interrupted" and seen["stopped_in"] < 3
    assert seen["split"] == ["x = 1", "y = 2"]
    assert seen["first_told"] == "replaced"
