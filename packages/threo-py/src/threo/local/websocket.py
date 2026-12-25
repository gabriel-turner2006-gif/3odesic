"""A small WebSocket (RFC 6455) implementation: enough for the 3odesic page to talk to Python on
the same computer, with no dependencies. The server side is used by threo; the client side is
used by the tests."""

from __future__ import annotations

import base64
import hashlib
import os
import struct
from typing import BinaryIO

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

CONT, TEXT, BINARY, CLOSE, PING, PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA

#: The largest message accepted from the page (a whole graph is far smaller).
MAX_MESSAGE = 64 * 1024 * 1024


class ConnectionClosed(Exception):
    """The other side went away."""


class ProtocolError(Exception):
    """A frame that breaks the protocol (the connection is then closed)."""


def accept_key(key: str) -> str:
    """The ``Sec-WebSocket-Accept`` answer to a client's ``Sec-WebSocket-Key``."""
    return base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")


def _apply_mask(data: bytes, mask: bytes) -> bytes:
    n = len(data)
    if not n:
        return data
    key = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(key, "little")).to_bytes(n, "little")


def encode_frame(opcode: int, payload: bytes = b"", *, mask: bool = False) -> bytes:
    """One complete frame. Servers send unmasked frames; clients must mask theirs."""
    n = len(payload)
    head = bytearray([0x80 | opcode])
    bit = 0x80 if mask else 0
    if n < 126:
        head.append(bit | n)
    elif n < 1 << 16:
        head.append(bit | 126)
        head += struct.pack(">H", n)
    else:
        head.append(bit | 127)
        head += struct.pack(">Q", n)
    if mask:
        key = os.urandom(4)
        head += key
        payload = _apply_mask(payload, key)
    return bytes(head) + payload


def close_payload(code: int = 1000, reason: str = "") -> bytes:
    return struct.pack(">H", code) + reason.encode("utf-8")[:120]


class FrameReader:
    """Reads whole messages from a stream, joining fragments. Control frames (close, ping,
    pong) are returned as they arrive, even between the fragments of a message."""

    def __init__(self, stream: BinaryIO, *, expect_masked: bool = True) -> None:
        self.stream = stream
        self.expect_masked = expect_masked
        self._opcode: int | None = None
        self._parts: list[bytes] = []
        self._size = 0

    def _read(self, n: int) -> bytes:
        data = self.stream.read(n) if n else b""
        if data is None or len(data) < n:
            raise ConnectionClosed
        return data

    def next_message(self) -> tuple[int, bytes]:
        while True:
            b0, b1 = self._read(2)
            fin, rsv, op = b0 & 0x80, b0 & 0x70, b0 & 0x0F
            masked, n = b1 & 0x80, b1 & 0x7F
            if rsv:
                raise ProtocolError("reserved bits set")
            if bool(masked) != self.expect_masked:
                raise ProtocolError("wrong masking")
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if op >= 0x8 and (not fin or n > 125):
                raise ProtocolError("bad control frame")
            if self._size + n > MAX_MESSAGE:
                raise ProtocolError("message too large")
            key = self._read(4) if masked else b""
            data = self._read(n)
            if key:
                data = _apply_mask(data, key)
            if op >= 0x8:
                return op, data
            if op == CONT:
                if self._opcode is None:
                    raise ProtocolError("continuation without a message")
            else:
                if self._opcode is not None:
                    raise ProtocolError("new message before the last one ended")
                if op not in (TEXT, BINARY):
                    raise ProtocolError(f"unknown opcode {op}")
                self._opcode = op
            self._parts.append(data)
            self._size += n
            if fin:
                opcode, payload = self._opcode, b"".join(self._parts)
                self._opcode, self._parts, self._size = None, [], 0
                return opcode, payload
