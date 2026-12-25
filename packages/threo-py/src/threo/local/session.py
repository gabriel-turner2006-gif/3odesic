"""The Python side of the local app: the same kernel as in the browser, on this computer's Python.

The kernel runs on the main thread, in an asyncio loop (loops and ``await threo.frame()`` need
one). The web server runs on other threads, so it can still take a Stop while a cell is busy.
Stop is delivered as KeyboardInterrupt, the way Pyodide delivers it in the browser, but only
while cell code is running: the main thread's stack is checked first, so the interrupt never
lands inside asyncio or this module.

Messages follow the browser worker's protocol (packages/app/src/kernel/protocol.ts).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import sys
import threading
import time
from types import FrameType
from typing import Any, Protocol

from ..kernel import Kernel, api_reference, preimport

#: cells are compiled with this filename prefix (see kernel.Cell.filename)
CELL_FILE = "<3o:"


class Connection(Protocol):
    def send_json(self, msg: dict) -> None: ...
    def send_update(self, text: str, bufs: list[bytes]) -> None: ...
    def close(self, code: int = 1000, reason: str = "") -> None: ...


def in_cell(frame: FrameType | None) -> bool:
    """Is cell code (or a function a cell defined) on this stack?"""
    while frame is not None:
        if frame.f_code.co_filename.startswith(CELL_FILE):
            return True
        frame = frame.f_back
    return False


def log(text: str) -> None:
    # not print(): the kernel sends sys.stdout to whichever cell is running
    if sys.__stderr__ is not None:
        print(text, file=sys.__stderr__, flush=True)


class Host:
    """Owns the kernel and the page connected to it (one page at a time: a newer one takes over)."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.conn: Connection | None = None
        self.kernel: Kernel | None = None
        self.queue: list[dict] = []
        self.pumping = False
        self.prepared: dict[str, str] = {}
        self.manifest_sent = False
        self.quit = False
        self.main_ident: int | None = None
        #: a Stop (or time limit) from the page that hasn't reached cell code yet
        self.pending_interrupt = False
        self._interrupt_wanted = threading.Event()
        self._interrupter: threading.Thread | None = None

    # -- called from the server's threads ---------------------------------------------------

    def connected(self, conn: Connection, seed: Any) -> None:
        self._soon(self._on_init, conn, seed)

    def received(self, conn: Connection, msg: dict) -> None:
        self._soon(self._on_message, conn, msg)

    def disconnected(self, conn: Connection) -> None:
        self._soon(self._on_disconnect, conn)

    def interrupt(self, conn: Connection) -> None:
        if conn is self.conn:
            self.pending_interrupt = True
            self._interrupt_wanted.set()

    def stop(self) -> None:
        self.quit = True
        self._soon(self.loop.stop)

    def _soon(self, fn, *args) -> None:
        try:
            self.loop.call_soon_threadsafe(fn, *args)
        except RuntimeError:  # the loop is closed: shutting down
            pass

    # -- the main loop ----------------------------------------------------------------------

    def run(self) -> None:
        """Run until stop() or Ctrl+C. Must be called on the main thread for Stop to work."""
        asyncio.set_event_loop(self.loop)
        self.main_ident = threading.get_ident()
        previous = None
        if threading.current_thread() is threading.main_thread():
            previous = signal.signal(signal.SIGINT, self._on_sigint)
            self._interrupter = threading.Thread(target=self._deliver_interrupts, name="threo-interrupt", daemon=True)
            self._interrupter.start()
        try:
            while not self.quit:
                try:
                    self.loop.run_forever()
                except KeyboardInterrupt:
                    continue  # an interrupt that got past a task's own handling: carry on
        finally:
            if previous is not None:
                signal.signal(signal.SIGINT, previous)
            self._close_kernel()
            self._interrupt_wanted.set()
            pending = [t for t in asyncio.all_tasks(self.loop) if not t.done()]
            for t in pending:
                t.cancel()
            if pending:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self.loop.close()

    def _on_sigint(self, signum: int, frame: FrameType | None) -> None:
        if self.pending_interrupt:
            # from the page: interrupt cell code, never asyncio or the host itself
            if in_cell(frame):
                self.pending_interrupt = False
                raise KeyboardInterrupt
            return
        # Ctrl+C in the terminal: stop (twice: stop now, even if Python is stuck)
        if self.quit:
            os._exit(130)
        self.quit = True
        self._soon(self.loop.stop)
        if in_cell(frame):
            raise KeyboardInterrupt

    def _deliver_interrupts(self) -> None:
        """Turns a Stop into SIGINT on the main thread, once cell code is running there. Tries
        for up to two seconds, then forgets the Stop (nothing was running)."""
        while not self.quit:
            self._interrupt_wanted.wait()
            self._interrupt_wanted.clear()
            deadline = time.monotonic() + 2.0
            while self.pending_interrupt and not self.quit and time.monotonic() < deadline:
                frame = sys._current_frames().get(self.main_ident)  # noqa: SLF001
                if in_cell(frame):
                    if hasattr(signal, "pthread_kill"):
                        # a real signal, so time.sleep() and blocking calls wake up too
                        signal.pthread_kill(self.main_ident, signal.SIGINT)
                    else:  # Windows
                        import _thread

                        _thread.interrupt_main()
                    time.sleep(0.05)
                else:
                    time.sleep(0.01)
            self.pending_interrupt = False

    # -- the page -----------------------------------------------------------------------------

    def _send(self, msg: dict) -> None:
        if self.conn is not None:
            self.conn.send_json(msg)

    def _emit(self, text: str, bufs: list[bytes]) -> None:
        if self.conn is not None:
            self.conn.send_update(text, bufs)

    def _close_kernel(self) -> None:
        if self.kernel is not None:
            self.kernel.close()
            self.kernel = None
        self.queue.clear()
        self.prepared.clear()

    def _on_init(self, conn: Connection, seed: Any) -> None:
        old = self.conn
        if old is not None and old is not conn:
            old.send_json({"type": "replaced"})
            old.close(4000, "opened in another tab")
        self._close_kernel()
        self.conn = conn
        self.manifest_sent = False
        self.pending_interrupt = False
        try:
            seed = int(seed)
        except (TypeError, ValueError):
            seed = 0
        self.kernel = Kernel(
            emit=self._emit, seed=seed, on_cell_start=lambda cid: self._send({"type": "cell-start", "id": cid})
        )
        self._send({"type": "ready", "python": sys.version.split()[0], "executable": sys.executable})
        # the reference waits until the graph has drawn (or a moment has passed)
        self.loop.call_later(2.0, self._send_manifest)

    def _on_disconnect(self, conn: Connection) -> None:
        if conn is self.conn:
            self.conn = None
            self._close_kernel()
            log("The page was closed. Open the address above to carry on, or press Ctrl+C to stop.")

    def _on_message(self, conn: Connection, msg: dict) -> None:
        if conn is not self.conn or self.kernel is None:
            return
        kind = msg.get("type")
        if kind == "msg" and isinstance(msg.get("msg"), dict):
            self._enqueue(msg["msg"])
        elif kind == "call":
            self.loop.create_task(self._call(conn, msg.get("id"), msg.get("fn"), msg.get("args") or []))

    def _send_manifest(self) -> None:
        if self.manifest_sent or self.conn is None:
            return
        self.manifest_sent = True
        ref = api_reference()
        self._send({"type": "manifest", "manifest": ref["entries"], "categories": ref["categories"]})

    async def _call(self, conn: Connection, call_id: Any, fn: Any, args: list) -> None:
        k = self.kernel
        if k is None:
            return
        try:
            value = await k.handle({"type": "call", "fn": fn, "args": args})
            reply = {"type": "reply", "id": call_id, "value": str(value)}
        except Exception as e:  # noqa: BLE001
            reply = {"type": "reply", "id": call_id, "error": str(e)}
        if conn is self.conn:
            conn.send_json(reply)

    # -- running messages, as the browser worker does -------------------------------------------

    def _enqueue(self, m: dict) -> None:
        """Queue a message, dropping older ones it makes obsolete (only the newest edit, drag
        position or viewport matters)."""
        q = self.queue
        for i in range(len(q) - 1, -1, -1):
            o = q[i]
            same = o.get("type") == m.get("type")
            obsolete = same and (
                (m["type"] == "sync" and (o.get("origin") != "explicit" or m.get("origin") == "explicit"))
                or m["type"] == "viewport"
                or (m["type"] == "drag" and o.get("phase") == "move" and o.get("id") == m.get("id")
                    and o.get("index") == m.get("index"))
                or (m["type"] == "widget" and o.get("id") == m.get("id") and m.get("value") is not None
                    and o.get("value") is not None)
            )
            if obsolete:
                if m["type"] == "sync" and o.get("timeouts"):
                    m = {**m, "timeouts": sorted({*(m.get("timeouts") or []), *o["timeouts"]})}
                del q[i]
        q.append(m)
        if not self.pumping:
            self.loop.create_task(self._pump())

    async def _pump(self) -> None:
        if self.pumping or self.kernel is None:
            return
        self.pumping = True
        k = self.kernel
        handled = 0
        try:
            while self.queue and self.kernel is k:
                handled += 1
                m = self.queue.pop(0)
                self.pending_interrupt = False
                if m.get("type") == "sync":
                    self._prepare(m.get("cells") or [])
                kind = m.get("type")
                origin = m.get("origin") or ("drag" if kind == "drag" else "widget" if kind == "widget" else kind)
                self._send({"type": "busy", "origin": origin})
                try:
                    await k.handle(m)
                except KeyboardInterrupt:
                    pass
                except Exception as e:  # noqa: BLE001
                    log(f"kernel error: {e}")
                self._send({"type": "idle"})
        finally:
            self.pumping = False
            if handled and self.kernel is k:
                self._send_manifest()
            if self.queue and self.kernel is not None:
                self.loop.create_task(self._pump())

    def _prepare(self, cells: list) -> None:
        """Import what new or edited cells import before they run, so a slow first import
        (torch, scikit-learn) isn't counted against the time limit, and say what's importing."""
        shown = False

        def on_import(name: str) -> None:
            nonlocal shown
            shown = True
            self._send({"type": "packages", "text": f"Importing {name}…"})

        for c in cells:
            if not isinstance(c, dict) or c.get("kind", "code") != "code":
                continue
            code = str(c.get("code", ""))
            if self.prepared.get(c.get("id")) == code:
                continue
            self.prepared[c.get("id")] = code
            if re.search(r"\bimport\b", code):
                preimport(code, on_import)
        if shown:
            self._send({"type": "packages", "text": None})


def encode_json(msg: dict) -> bytes:
    return json.dumps(msg, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
