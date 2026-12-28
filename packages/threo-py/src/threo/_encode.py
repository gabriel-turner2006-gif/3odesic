"""Encoding protocol messages.

* :func:`encode_with_buffers` turns numpy arrays into ``{"$buf": i, "dtype": "f64"}`` references
  plus a list of raw byte buffers. This is how the 3odesic kernel ships large arrays to the browser
  without converting each number.
* :func:`to_jsonable` turns arrays into plain lists (NaN becomes null) for standalone HTML / JSON.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np


def _clean_scalar(v: Any) -> Any:
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def encode_with_buffers(msg: Any) -> tuple[str, list[bytes]]:
    buffers: list[bytes] = []

    def walk(v: Any) -> Any:
        if isinstance(v, np.ndarray):
            if v.dtype == np.uint8:
                buffers.append(np.ascontiguousarray(v).tobytes())
                return {"$buf": len(buffers) - 1, "dtype": "u8"}
            buffers.append(np.ascontiguousarray(v, dtype="<f8").tobytes())
            return {"$buf": len(buffers) - 1, "dtype": "f64"}
        if isinstance(v, dict):
            return {str(k): walk(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [walk(x) for x in v]
        return _clean_scalar(v)

    out = walk(msg)
    return json.dumps(out, separators=(",", ":"), allow_nan=False), buffers


def to_jsonable(msg: Any) -> Any:
    if isinstance(msg, np.ndarray) and msg.dtype == np.uint8:
        return msg.tolist()  # bytes (a picture's pixels) stay whole numbers
    if isinstance(msg, np.ndarray):
        return [_clean_scalar(x) for x in msg.astype(float).tolist()]
    if isinstance(msg, dict):
        return {str(k): to_jsonable(x) for k, x in msg.items()}
    if isinstance(msg, (list, tuple)):
        return [to_jsonable(x) for x in msg]
    return _clean_scalar(msg)
