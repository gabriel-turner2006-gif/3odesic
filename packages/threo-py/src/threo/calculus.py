"""Numerical calculus: derivatives, integrals, sums and products (Desmos's d/dx, ∫, ∑, ∏)."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from .functions import Fn


def derivative(f: Callable, x: Any = None, n: int = 1):
    """The n-th derivative of ``f``.

    ``derivative(f, 2.0)`` is a number; ``derivative(f)`` is a new function you can call or plot.
    Works on lists of x values too.
    """
    if n < 0 or n > 4:
        raise ValueError("derivative order n must be between 0 and 4")
    if x is None:
        def df(t):
            return derivative(f, t, n)

        name = getattr(f, "__name__", "f")
        return Fn(df, name=(f"({name})" if getattr(f, "_compound", False) else name) + "'" * n)
    xs = np.asarray(x, dtype=float)
    out = np.vectorize(lambda v: _deriv(f, v, n), otypes=[float])(xs)
    return float(out) if out.ndim == 0 else out


def _deriv(f: Callable, x: float, n: int) -> float:
    if n == 0:
        return float(f(x))
    h = (1e-3 if n > 1 else 1e-5) * max(1.0, abs(x))
    if n == 1:
        # 4th-order central difference
        return float((-f(x + 2 * h) + 8 * f(x + h) - 8 * f(x - h) + f(x - 2 * h)) / (12 * h))
    return (_deriv(f, x + h, n - 1) - _deriv(f, x - h, n - 1)) / (2 * h)


# Gauss–Kronrod 7–15 nodes and weights
_XGK = np.array([
    0.991455371120812639206854697526329, 0.949107912342758524526189684047851,
    0.864864423359769072789712788640926, 0.741531185599394439863864773280788,
    0.586087235467691130294144845693013, 0.405845151377397166906606412076961,
    0.207784955007898467600689403773245, 0.000000000000000000000000000000000,
])
_WGK = np.array([
    0.022935322010529224963732008058970, 0.063092092629978553290700663189204,
    0.104790010322250183839876322541518, 0.140653259715525918745189590510238,
    0.169004726639267902826583426598550, 0.190350578064785409913256402421014,
    0.204432940075298892414161999234649, 0.209482141084727828012999174891714,
])
_WG = np.array([
    0.129484966168869693270611432679082, 0.279705391489276667901467771423780,
    0.381830050505118944950369775488975, 0.417959183673469387755102040816327,
])


def _f_vec(f: Callable, xs: np.ndarray) -> np.ndarray:
    with np.errstate(all="ignore"):
        try:
            out = np.asarray(f(xs), dtype=float)
            if out.shape == xs.shape:
                return out
        except Exception:
            pass
        return np.array([float(f(float(v))) for v in xs])


def _gk15(f: Callable, a: float, b: float) -> tuple[float, float]:
    c, h = (a + b) / 2, (b - a) / 2
    nodes = np.concatenate([c - h * _XGK[:-1], [c], c + h * _XGK[:-1][::-1]])
    fv = _f_vec(f, nodes)
    w_k = np.concatenate([_WGK[:-1], [_WGK[-1]], _WGK[:-1][::-1]])
    k = h * float(np.dot(w_k, fv))
    # Gauss points are the odd-indexed Kronrod nodes (1,3,5) and the centre
    g_idx_left = [1, 3, 5]
    fg = np.array([fv[i] for i in g_idx_left] + [fv[7]] + [fv[14 - i] for i in g_idx_left[::-1]])
    w_g = np.concatenate([_WG[:-1], [_WG[-1]], _WG[:-1][::-1]])
    g = h * float(np.dot(w_g, fg))
    return k, abs(k - g)


def integral(f: Callable, a: float, b: float, *, tol: float = 1e-10) -> float:
    """∫ f(x) dx from a to b (adaptive Gauss–Kronrod; infinite limits are allowed)."""
    a, b = float(a), float(b)
    if a == b:
        return 0.0
    if a > b:
        return -integral(f, b, a, tol=tol)
    if math.isinf(a) or math.isinf(b):
        # substitute x = t / (1 - t²) on (-1, 1)
        g = lambda t: f(t / (1 - t * t)) * (1 + t * t) / (1 - t * t) ** 2
        ta = -1.0 if math.isinf(a) else _inv_sub(a)
        tb = 1.0 if math.isinf(b) else _inv_sub(b)
        eps = 1e-12
        return integral(g, ta + (eps if math.isinf(a) else 0), tb - (eps if math.isinf(b) else 0), tol=tol)
    total = 0.0
    stack = [(a, b, 0)]
    while stack:
        lo, hi, depth = stack.pop()
        val, err = _gk15(f, lo, hi)
        if err <= max(tol, 1e-13 * abs(val)) * (hi - lo) / (b - a) * 50 or depth > 40:
            total += val
        else:
            mid = (lo + hi) / 2
            stack.append((lo, mid, depth + 1))
            stack.append((mid, hi, depth + 1))
    return total


def _inv_sub(x: float) -> float:
    if x == 0:
        return 0.0
    return (-1 + math.sqrt(1 + 4 * x * x)) / (2 * x)


def summation(f: Callable, a: int, b: int):
    """∑ f(k) for k = a … b (inclusive)."""
    return sum(f(k) for k in range(int(a), int(b) + 1))


def product(f: Callable, a: int, b: int):
    """∏ f(k) for k = a … b (inclusive)."""
    out: Any = 1
    for k in range(int(a), int(b) + 1):
        out = out * f(k)
    return out
