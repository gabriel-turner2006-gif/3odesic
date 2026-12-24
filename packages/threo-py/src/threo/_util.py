from __future__ import annotations

import numbers
from decimal import Decimal
from typing import Any

import numpy as np


def is_number(x: Any) -> bool:
    return isinstance(x, numbers.Number) and not isinstance(x, bool) or isinstance(x, np.number)


def as_float_array(x: Any, name: str = "list") -> np.ndarray:
    """Coerce a number, list, tuple, numpy array, State or Slider into a 1-D float array."""
    if hasattr(x, "_threo_value"):
        x = x._threo_value()
    arr = np.asarray(x, dtype=float)
    if arr.ndim == 0:
        arr = arr.reshape(1)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be a flat list of numbers, got shape {arr.shape}")
    return arr


def scalar_or_array(arr: np.ndarray, like: Any):
    """Return a Python float if the input was a scalar, otherwise the array."""
    if np.ndim(like) == 0 and not hasattr(like, "__len__"):
        return float(arr.reshape(-1)[0]) if np.ndim(arr) else float(arr)
    return arr


def fmt_num(v: float, sig: int = 12) -> str:
    """Format a number the way 3odesic displays it (Desmos-like: up to `sig` significant digits)."""
    if isinstance(v, (bool, np.bool_)):
        return "true" if v else "false"
    if isinstance(v, (int, np.integer)):
        return fmt_int(int(v), sig)
    try:
        f = float(v)
    except (TypeError, ValueError):
        return repr(v)
    if f != f:
        return "undefined"
    if f in (float("inf"), float("-inf")):
        return "∞" if f > 0 else "-∞"
    if f == 0:
        return "0"
    s = format(f, f".{sig}g")
    if "e" in s:
        mant, exp = s.split("e")
        return f"{mant}×10^{int(exp)}"
    return s


def fmt_int(n: int, sig: int = 12) -> str:
    """An integer: exact up to ``sig`` digits, then scientific (``1×10^1000``) like a float.

    Works for integers of any size (Python refuses ``str()`` past 4300 digits)."""
    a = abs(n)
    if a < 10**sig:
        return str(n)
    # keep only the leading digits before formatting, so huge numbers stay fast
    e = int((a.bit_length() - 1) * 0.30102999566398120)
    shift = max(0, e - sig - 4)
    d = Decimal(a // 10**shift).scaleb(shift)
    mant, exp = format(d, f".{sig - 1}e").split("e")
    if "." in mant:
        mant = mant.rstrip("0").rstrip(".")
    return f"{'-' if n < 0 else ''}{mant}×10^{int(exp)}"


def exact_int(n: int, limit: int = 4300) -> str | None:
    """All the digits of ``n``, if it has at most ``limit`` of them."""
    try:
        s = str(n)
    except ValueError:  # over Python's int-to-str digit limit
        return None
    return s if len(s.lstrip("-")) <= limit else None
