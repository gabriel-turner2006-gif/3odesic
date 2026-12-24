"""Turning Python functions into drawable samples for the current viewport."""

from __future__ import annotations

import math
import warnings
from collections.abc import Callable
from typing import Any

import numpy as np

from ._runtime import RT

MAX_BREAK_CANDIDATES = 200


class SampleErrors:
    """Remembers the first exception a plotted function raised, to report it on its cell."""

    def __init__(self) -> None:
        self.first: BaseException | None = None

    def note(self, e: BaseException) -> None:
        if self.first is None and not isinstance(e, (ZeroDivisionError, ArithmeticError)):
            self.first = e


def _scalar(f: Callable, x: float, errs: SampleErrors | None = None, *args) -> float:
    try:
        v = f(x, *args)
        if isinstance(v, complex):
            return v.real if abs(v.imag) < 1e-12 else math.nan
        return float(v)
    except KeyboardInterrupt:
        raise
    except Exception as e:  # noqa: BLE001 - user code
        if errs is not None:
            errs.note(e)
        return math.nan


def eval_vectorized(f: Callable, xs: np.ndarray, errs: SampleErrors | None = None) -> np.ndarray:
    """Evaluate ``f`` on an array, trying a single vectorised call before a per-element loop."""
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            out = f(xs)
            if hasattr(out, "_threo_value"):
                out = out._threo_value()
            arr = np.asarray(out)
            if np.iscomplexobj(arr):
                arr = np.where(np.abs(arr.imag) < 1e-12, arr.real, np.nan)
            arr = arr.astype(float)
            if arr.shape == xs.shape:
                return arr
            if arr.ndim == 0:
                return np.full(xs.shape, float(arr))
        except KeyboardInterrupt:
            raise
        except Exception:  # noqa: BLE001 - fall back to scalar calls
            pass
        flat = np.fromiter((_scalar(f, float(v), errs) for v in xs.ravel()), dtype=float, count=xs.size)
        return flat.reshape(xs.shape)


def eval_grid(f: Callable, X: np.ndarray, Y: np.ndarray, errs: SampleErrors | None = None) -> np.ndarray:
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            out = np.asarray(f(X, Y))
            if out.dtype == bool:
                out = out.astype(float)
            out = out.astype(float)
            if out.shape == X.shape:
                return out
            if out.ndim == 0:
                return np.full(X.shape, float(out))
        except KeyboardInterrupt:
            raise
        except Exception:  # noqa: BLE001
            pass
        vals = np.empty(X.size)
        for i, (x, y) in enumerate(zip(X.ravel(), Y.ravel())):
            vals[i] = _scalar(lambda a, b: f(a, b), float(x), errs, float(y))
        return vals.reshape(X.shape)


def axis_range(axis: str = "x") -> tuple[float, float, int, float]:
    """(lo, hi, n samples, pixel size in the other axis' units) for sampling along an axis."""
    vp = RT.viewport
    w, h = RT.pixels
    if axis == "x":
        lo, hi, px, other_span, other_px = vp.xmin, vp.xmax, w, vp.ymax - vp.ymin, h
    else:
        lo, hi, px, other_span, other_px = vp.ymin, vp.ymax, h, vp.xmax - vp.xmin, w
    span = hi - lo
    if RT.static:
        mid = (lo + hi) / 2
        return mid - 2.5 * span, mid + 2.5 * span, 6000, other_span / max(other_px, 1)
    lo, hi = lo - 0.25 * span, hi + 0.25 * span
    n = int(min(4000, max(400, px * 1.5)))
    return lo, hi, n, other_span / max(other_px, 1)


def sample_function(f: Callable, axis: str = "x", domain: tuple[float, float] | None = None,
                    errs: SampleErrors | None = None) -> tuple[np.ndarray, np.ndarray]:
    lo, hi, n, pixel = axis_range(axis)
    if domain is not None:
        lo, hi = max(lo, domain[0]), min(hi, domain[1])
        if hi <= lo:
            return np.array([]), np.array([])
    ts = np.linspace(lo, hi, n)
    vs = eval_vectorized(f, ts, errs)
    return insert_breaks(f, ts, vs, pixel, errs)


def insert_breaks(f: Callable, ts: np.ndarray, vs: np.ndarray, pixel: float,
                  errs: SampleErrors | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Find jump discontinuities (tan, floor, 1/x…) by bisection and break the line there."""
    if len(ts) < 2:
        return ts, vs
    dv = np.abs(np.diff(vs))
    thresh = 12 * pixel
    with np.errstate(invalid="ignore"):
        cand = np.nonzero((dv > thresh) & np.isfinite(dv))[0]
    if len(cand) == 0:
        return ts, vs
    if len(cand) > MAX_BREAK_CANDIDATES:
        cand = cand[np.argsort(-dv[cand])[:MAX_BREAK_CANDIDATES]]
    breaks = []
    for i in cand:
        a, b = float(ts[i]), float(ts[i + 1])
        va, vb = float(vs[i]), float(vs[i + 1])
        jump = True
        for _ in range(30):
            m = (a + b) / 2
            vm = _scalar(f, m, errs)
            if not math.isfinite(vm):
                break
            if abs(vm - va) >= abs(vb - vm):
                b, vb = m, vm
            else:
                a, va = m, vm
            if abs(vb - va) < 2 * pixel:
                jump = False
                break
        if jump:
            breaks.append(i)
    if not breaks:
        return ts, vs
    idx = np.array(sorted(breaks)) + 1
    mids = (ts[idx - 1] + ts[idx]) / 2
    return np.insert(ts, idx, mids), np.insert(vs, idx, np.nan)


def grid_spec(cell_px: float) -> tuple[float, float, float, float, int, int]:
    vp = RT.viewport
    w, h = RT.pixels
    if RT.static:
        cx, cy = (vp.xmin + vp.xmax) / 2, (vp.ymin + vp.ymax) / 2
        sx, sy = (vp.xmax - vp.xmin) * 1.5, (vp.ymax - vp.ymin) * 1.5
        return cx - sx, cx + sx, cy - sy, cy + sy, 360, 360
    sx, sy = (vp.xmax - vp.xmin) * 0.1, (vp.ymax - vp.ymin) * 0.1
    nx = int(min(400, max(40, w * 1.2 / cell_px)))
    ny = int(min(400, max(40, h * 1.2 / cell_px)))
    return vp.xmin - sx, vp.xmax + sx, vp.ymin - sy, vp.ymax + sy, nx, ny


def sample_grid(f: Callable, cell_px: float, errs: SampleErrors | None = None) -> dict[str, Any]:
    xmin, xmax, ymin, ymax, nx, ny = grid_spec(cell_px)
    xs = np.linspace(xmin, xmax, nx)
    ys = np.linspace(ymin, ymax, ny)
    X, Y = np.meshgrid(xs, ys)
    vals = eval_grid(f, X, Y, errs)
    return {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax, "nx": nx, "ny": ny, "values": vals.ravel()}


# --------------------------------------------------------------------------------------------
# Inequalities with smooth edges
#
# A predicate like ``lambda x, y: y < x**2`` only says inside/outside, which gives a jagged edge.
# We evaluate it on coordinate arrays that remember, through each comparison, *how far* inside a
# sample is (``x**2 - y`` here). ``&``, ``|`` and ``~`` combine those margins (min, max, negate),
# so the boundary can be traced exactly where the margin crosses zero.


class _Coord(np.ndarray):
    def _cmp(self, other, sign):
        a = np.asarray(self, dtype=float)
        b = np.asarray(other, dtype=float)
        margin = (b - a) if sign < 0 else (a - b)
        out = np.asarray(margin > 0).view(_Cond)
        out.margin = margin
        return out

    def __lt__(self, other):
        return self._cmp(other, -1)

    def __le__(self, other):
        return self._cmp(other, -1)

    def __gt__(self, other):
        return self._cmp(other, 1)

    def __ge__(self, other):
        return self._cmp(other, 1)

    def __eq__(self, other):  # an equation: remember how far apart the two sides are
        diff = np.asarray(self, dtype=float) - np.asarray(other, dtype=float)
        out = np.asarray(diff == 0).view(_Eq)
        out.diff = diff
        return out

    __hash__ = None  # type: ignore[assignment]


class _Eq(np.ndarray):
    """``lhs == rhs`` evaluated on coordinates; ``diff`` is ``lhs - rhs``, zero on the curve."""

    diff: np.ndarray

    def __array_finalize__(self, obj):
        self.diff = getattr(obj, "diff", None)


def _coords(v: Any) -> Any:
    return np.asarray(v, dtype=float).view(_Coord)


def xy_kind(f: Callable) -> str:
    """How a function of (x, y) reads: ``"equation"`` (``x**2 + y**2 == 1``), ``"inequality"``
    (``y < x**2``) or ``"expression"`` (a number; its curve is where it equals 0)."""
    X, Y = np.meshgrid(np.array([-1.3, 0.7]), np.array([-0.9, 1.1]))
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for args in ((_coords(X), _coords(Y)), (0.7, 1.1)):
            try:
                out = f(*args)
            except KeyboardInterrupt:
                raise
            except Exception:  # noqa: BLE001
                continue
            if isinstance(out, _Eq) and out.diff is not None:
                return "equation"
            if isinstance(out, (_Cond, bool, np.bool_)) or np.asarray(out).dtype == bool:
                return "inequality"
            return "expression"
    return "expression"


def equation_field(f: Callable) -> Callable:
    """``f(x, y)`` as a number that is zero on its curve: ``lhs - rhs`` for an equation."""

    def g(x: Any, y: Any) -> Any:
        out = f(_coords(x), _coords(y))
        diff = getattr(out, "diff", None)
        return np.asarray(diff if diff is not None else out, dtype=float)

    return g


class _Cond(np.ndarray):
    margin: np.ndarray

    def __array_finalize__(self, obj):
        self.margin = getattr(obj, "margin", None)

    def _combine(self, other, fn):
        om = getattr(other, "margin", None)
        if self.margin is None or om is None:
            return np.asarray(fn(np.asarray(self, bool), np.asarray(other, bool)))
        m = np.minimum(self.margin, om) if fn is np.logical_and else np.maximum(self.margin, om)
        out = np.asarray(m > 0).view(_Cond)
        out.margin = m
        return out

    def __and__(self, other):
        return self._combine(other, np.logical_and)

    __rand__ = __and__

    def __or__(self, other):
        return self._combine(other, np.logical_or)

    __ror__ = __or__

    def __invert__(self):
        out = np.asarray(~np.asarray(self, bool)).view(_Cond)
        out.margin = None if self.margin is None else -self.margin
        return out


def region_field(pred: Callable, X: np.ndarray, Y: np.ndarray, errs: SampleErrors | None = None) -> np.ndarray:
    """Values > 0.5 inside the region; a continuous field (margin + 0.5) when possible."""
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            out = pred(X.view(_Coord), Y.view(_Coord))
            margin = getattr(out, "margin", None)
            if margin is not None and np.shape(margin) == X.shape:
                return np.nan_to_num(np.asarray(margin, dtype=float), nan=-1.0) + 0.5
            arr = np.asarray(out)
            if arr.shape == X.shape:
                if arr.dtype != bool:  # a number: positive means inside
                    return np.nan_to_num(arr.astype(float), nan=-1.0) + 0.5
                return arr.astype(float)
        except KeyboardInterrupt:
            raise
        except Exception:  # noqa: BLE001
            pass
    vals = eval_grid(lambda a, b: 1.0 if pred(a, b) else 0.0, X, Y, errs)
    return np.nan_to_num(vals, nan=0.0)


def sample_region(pred: Callable, cell_px: float, errs: SampleErrors | None = None) -> dict[str, Any]:
    xmin, xmax, ymin, ymax, nx, ny = grid_spec(cell_px)
    X, Y = np.meshgrid(np.linspace(xmin, xmax, nx), np.linspace(ymin, ymax, ny))
    return {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax, "nx": nx, "ny": ny,
            "values": region_field(pred, X, Y, errs).ravel()}
