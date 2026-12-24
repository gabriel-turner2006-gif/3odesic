"""How values are shown under a cell (the ``= …`` line in 3odesic)."""

from __future__ import annotations

import inspect
from typing import Any

import numpy as np

from ._util import exact_int, fmt_int, fmt_num, is_number
from .functions import Fn, is_plain_function

MAX_ITEMS = 200


def format_value(v: Any) -> dict | None:
    """A small JSON-able description of a value, or None for "show nothing"."""
    from .controls import Button, Slider, State
    from .geometry import Point, PointArray
    from .scene import Plot

    from .nn import Tensor

    if isinstance(v, Tensor):
        v = float(v.data) if v.data.ndim == 0 else v.data
    if v is None or isinstance(v, (Plot, Button)):
        return None
    if isinstance(v, (list, tuple)) and v and all(isinstance(x, Plot) for x in v):
        return None
    if isinstance(v, Slider):
        return None  # the slider widget itself is shown
    if isinstance(v, State):
        inner = format_value(v.value)
        return inner
    if isinstance(v, (bool, np.bool_)):
        return {"type": "scalar", "text": "True" if v else "False"}
    if is_number(v):
        if isinstance(v, complex):
            return {"type": "scalar", "text": _fmt_complex(v)}
        text = fmt_num(v)
        if isinstance(v, (int, np.integer)) and "×" in text:
            exact = exact_int(int(v))
            return {"type": "scalar", "text": text, **({"exact": exact} if exact else {})}
        return {"type": "scalar", "text": text}
    if isinstance(v, Fn) or is_plain_function(v):
        return {"type": "text", "text": repr(v) if isinstance(v, Fn) else f"{v.__name__}{_sig(v)}"}
    if isinstance(v, str):
        return {"type": "text", "text": _clip(repr(v), 2000)}
    if isinstance(v, Point):
        return {"type": "scalar", "text": f"({fmt_num(v.x, 6)}, {fmt_num(v.y, 6)})"}
    if isinstance(v, PointArray):
        items = [f"({fmt_num(a, 4)}, {fmt_num(b, 4)})" for a, b in v._data[:MAX_ITEMS]]
        return {"type": "list", "items": items, "length": len(v), "noun": "point" if len(v) == 1 else "points"}
    if isinstance(v, np.ndarray):
        if v.ndim == 1:
            items = [_fmt_item(x) for x in v[:MAX_ITEMS]]
            return {"type": "list", "items": items, "length": int(v.shape[0]), "noun": "element list"}
        shape = "×".join(str(s) for s in v.shape)
        return {"type": "text", "text": f"{shape} array\n" + _clip(np.array2string(v, threshold=60, precision=4), 2000)}
    if isinstance(v, (list, tuple)):
        items = [_fmt_item(x) for x in list(v)[:MAX_ITEMS]]
        noun = "element list" if isinstance(v, list) else "element tuple"
        return {"type": "list", "items": items, "length": len(v), "noun": noun}
    if isinstance(v, (set, frozenset)):
        items = [_fmt_item(x) for x in list(v)[:MAX_ITEMS]]
        return {"type": "list", "items": items, "length": len(v), "noun": "element set", "braces": "{}"}
    if isinstance(v, dict):
        items = [f"{_fmt_item(k)}: {_fmt_item(x)}" for k, x in list(v.items())[:MAX_ITEMS]]
        return {"type": "list", "items": items, "length": len(v), "noun": "key dict", "braces": "{}"}
    return {"type": "text", "text": _clip(_safe_repr(v), 2000)}


def _fmt_item(x: Any) -> str:
    from .geometry import Point

    if isinstance(x, (bool, np.bool_)):
        return "True" if x else "False"
    if is_number(x) and not isinstance(x, complex):
        return fmt_short(x)
    if isinstance(x, Point):
        return f"({fmt_num(x.x, 4)}, {fmt_num(x.y, 4)})"
    if isinstance(x, np.ndarray) and x.ndim == 1 and x.size <= 6:
        return "[" + ", ".join(_fmt_item(v) for v in x) + "]"
    return _clip(_safe_repr(x), 120)


def _sig(f: Any) -> str:
    try:
        return str(inspect.signature(f))
    except (TypeError, ValueError):
        return "(…)"


def fmt_short(x: Any) -> str:
    """A list element: 4 decimal places for ordinary sizes (0.0389, 12.5), significant digits otherwise."""
    if isinstance(x, (int, np.integer)):
        return fmt_int(int(x), 7)
    f = float(x)
    if f == f and 1e-3 <= abs(f) < 1e7:
        s = f"{f:.4f}".rstrip("0").rstrip(".")
        return s if s not in ("-0", "") else "0"
    return fmt_num(f, 4)


def _fmt_complex(z: complex) -> str:
    sign = "+" if z.imag >= 0 else "-"
    return f"{fmt_num(z.real)} {sign} {fmt_num(abs(z.imag))}i"


def _safe_repr(x: Any) -> str:
    try:
        return repr(x)
    except Exception as e:  # noqa: BLE001
        return f"<{type(x).__name__}: repr failed: {e}>"


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"
