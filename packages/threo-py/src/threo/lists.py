"""List helpers modelled on Desmos's list functions."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from ._util import is_number


def seq(a: float, b: float | None = None, step: float = 1):
    """Inclusive range, like Desmos ``[a...b]``.

    ``seq(5)`` is ``[1, 2, 3, 4, 5]``; ``seq(0, 1, 0.25)`` is ``[0, 0.25, 0.5, 0.75, 1]``.
    """
    if b is None:
        a, b = 1, a
    if step == 0:
        raise ValueError("seq step can't be 0")
    count = math.floor((b - a) / step + 1e-9) + 1
    if count <= 0:
        return np.array([], dtype=float)
    out = a + step * np.arange(count)
    if all(float(v).is_integer() for v in (a, step)):
        return out.astype(int)
    return out


def length(items: Any) -> int:
    """Number of elements."""
    return len(items)


def total(items: Any):
    """Sum of the elements."""
    arr = np.asarray(items)
    if arr.ndim == 2 and arr.shape[1] == 2:
        from .geometry import Point

        s = arr.sum(axis=0)
        return Point(float(s[0]), float(s[1]))
    s = arr.sum()
    return s.item() if hasattr(s, "item") else s


def count(items: Any, condition: Callable[[Any], bool] | None = None) -> int:
    """Number of elements, or the number for which ``condition(x)`` is true."""
    if condition is None:
        return len(items)
    return sum(1 for x in items if condition(x))


def sort(items: Any, key: Any = None, *, reverse: bool = False):
    """Sorted copy of ``items``.

    ``key`` may be a function (Python style) or a list of sort keys (Desmos style:
    ``sort(names, ages)`` orders ``names`` by ``ages``).
    """
    from .geometry import PointArray

    seq_items = list(items)
    if key is None:
        order = sorted(range(len(seq_items)), key=lambda i: _sort_key(seq_items[i]), reverse=reverse)
    elif callable(key):
        order = sorted(range(len(seq_items)), key=lambda i: key(seq_items[i]), reverse=reverse)
    else:
        keys = list(key)
        if len(keys) != len(seq_items):
            raise ValueError("sort(list, keys): keys must be the same length as the list")
        order = sorted(range(len(seq_items)), key=lambda i: _sort_key(keys[i]), reverse=reverse)
    if isinstance(items, PointArray):
        return items[np.asarray(order, dtype=int)]
    if isinstance(items, np.ndarray):
        return items[np.asarray(order, dtype=int)]
    out = [seq_items[i] for i in order]
    if out and all(is_number(v) for v in out):
        return np.asarray(out)
    return out


def _sort_key(v: Any):
    if isinstance(v, (float, np.floating)) and v != v:
        return (1, 0.0)  # NaN sorts last
    return (0, v)


def unique(items: Iterable) -> Any:
    """Elements of ``items`` with duplicates removed, keeping first-seen order."""
    seen: list = []
    out = []
    for x in items:
        k = _hashable(x)
        if k in seen:
            continue
        seen.append(k)
        out.append(x)
    if isinstance(items, np.ndarray):
        return np.asarray(out, dtype=items.dtype)
    return out


def _hashable(x: Any):
    if isinstance(x, np.ndarray):
        return tuple(x.tolist())
    try:
        hash(x)
        return x
    except TypeError:
        try:
            return tuple(x)
        except TypeError:
            return repr(x)


def join(*parts: Any):
    """Concatenate lists (and single values) into one list, like Desmos ``join``."""
    from .geometry import Point, PointArray

    if parts and all(isinstance(p, (Point, PointArray)) for p in parts):
        return PointArray.from_points([q for p in parts for q in (p if isinstance(p, PointArray) else [p])])
    flat: list = []
    for p in parts:
        if isinstance(p, (list, tuple, np.ndarray)):
            flat.extend(list(p))
        else:
            flat.append(p)
    if flat and all(is_number(v) for v in flat):
        return np.asarray(flat)
    return flat


def repeat(value: Any, n: int) -> list:
    """A list of ``n`` copies of ``value``."""
    if is_number(value):
        return np.full(int(n), value)
    return [value for _ in range(int(n))]
