"""Numerical calculus: derivatives, integrals, sums and products (Desmos's d/dx, ∫, ∑, ∏)."""

from __future__ import annotations

import heapq
import math
import warnings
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
    # the derivative of a derivative is a higher derivative of the original, worked out in one
    # go: differencing a difference loses accuracy (x³''' at 2 came out as 6.17, not 6)
    of = getattr(f, "_derivative_of", None)
    if of is not None and of[1] + n <= 4:
        f, n = of[0], of[1] + n
    if x is None:
        def df(t):
            return derivative(f, t, n)

        name = getattr(f, "__name__", "f")
        d = Fn(df, name=(f"({name})" if getattr(f, "_compound", False) else name) + "'" * n)
        d._derivative_of = (f, n)  # type: ignore[attr-defined]
        return d
    xs = np.asarray(x, dtype=float)
    out = np.vectorize(lambda v: _deriv(f, v, n), otypes=[float])(xs)
    return float(out) if out.ndim == 0 else out


# 4th-order central differences: the weights of f(x + k·h) for k = -m…m, and the divisor (times hⁿ)
_STENCILS = {
    1: ((1, -8, 0, 8, -1), 12),
    2: ((-1, 16, -30, 16, -1), 12),
    3: ((1, -8, 13, 0, -13, 8, -1), 8),
    4: ((-1, 12, -39, 56, -39, 12, -1), 6),
}
# the step for each order, relative to max(1, |x|): small enough for the formula to be accurate,
# large enough that rounding in f's values doesn't swamp it
_STEPS = {1: 1e-5, 2: 1e-3, 3: 3e-3, 4: 6e-3}


def _deriv(f: Callable, x: float, n: int) -> float:
    if n == 0:
        return float(f(x))
    weights, div = _STENCILS[n]
    m = len(weights) // 2
    # a power of two, so that x + k·h has no rounding of its own
    h = 2.0 ** round(math.log2(_STEPS[n] * max(1.0, abs(x))))
    ys = [float(f(x + k * h)) if c else 0.0 for k, c in zip(range(-m, m + 1), weights)]
    d = math.fsum(c * y for c, y in zip(weights, ys)) / (div * h**n)
    # digits below the rounding noise in f's values aren't real: drop them, so that the third
    # derivative of x³ is 6 and not 5.99999999887
    noise = 1.1e-16 * sum(abs(c * y) for c, y in zip(weights, ys)) / (div * h**n)
    if math.isfinite(d) and noise > 0:
        d = round(d, max(-300, min(300, -math.floor(math.log10(100 * noise)))))
    return d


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
    """∫ f(x) dx from a to b (adaptive Gauss–Kronrod; infinite limits are allowed).

    An integral that doesn't converge, like 1/x from 0 to 1, is undefined (nan), as in Desmos.
    """
    a, b = float(a), float(b)
    if math.isnan(a) or math.isnan(b):
        return math.nan
    if a == b:
        return 0.0
    if a > b:
        return -integral(f, b, a, tol=tol)
    if math.isinf(a) or math.isinf(b):
        # substitute x = t / (1 - t²) on (-1, 1)
        g = lambda t: f(t / (1 - t * t)) * (1 + t * t) / (1 - t * t) ** 2
        ta = -1.0 if math.isinf(a) else _inv_sub(a)
        tb = 1.0 if math.isinf(b) else _inv_sub(b)
        return _adaptive(g, ta, tb, tol)
    return _adaptive(f, a, b, tol)


def _adaptive(f: Callable, a: float, b: float, tol: float, budget: int = 2000) -> float:
    """Split the piece with the largest error estimate until the total error is small. If that
    takes more than ``budget`` splits and the error is still large, the integral diverges."""
    def piece(lo: float, hi: float) -> tuple[float, float]:
        val, err = _gk15(f, lo, hi)
        if not (math.isfinite(val) and math.isfinite(err)):
            if hi - lo <= 64 * math.ulp(max(abs(lo), abs(hi))):
                return 0.0, 0.0  # as narrow as numbers get: what its neighbours hold decides
            return 0.0, math.inf  # infinite or undefined here: it has to be split
        return val, err

    val, err = piece(a, b)
    heap = [(-err, a, b, val)]
    total, total_err, bad = val, (err if math.isfinite(err) else 0.0), (0 if math.isfinite(err) else 1)
    def blows_up() -> bool:
        # Next to a pole (1/x, tan at π/2) the pieces within a millionth and within a billionth
        # of it hold much the same amount, however close they get; next to a spike that
        # integrates (1/√x, x^-0.8) what they hold shrinks as they get closer.
        def near(width: float) -> float:
            return math.fsum(abs(v) for _, lo, hi, v in heap if hi - lo < width * (b - a))

        n9 = near(1e-9)
        if n9 <= 1e-3 * max(1.0, math.fsum(abs(v) for *_, v in heap)):
            return False
        return near(1e-12) > 0.45 * n9

    for n in range(budget):
        if not bad and total_err <= max(tol, 1e-12 * abs(total)):
            if blows_up():
                break
            return math.fsum(v for *_, v in heap)
        if n and n % 100 == 0 and blows_up():
            break  # a pole: more splitting won't help
        e, lo, hi, v = heap[0]
        mid = (lo + hi) / 2
        if not lo < mid < hi:  # the worst piece can't be split any finer
            break
        heapq.heappop(heap)
        total -= v
        if math.isinf(e):
            bad -= 1
        else:
            total_err += e  # e is the negated error
        for x0, x1 in ((lo, mid), (mid, hi)):
            pv, pe = piece(x0, x1)
            heapq.heappush(heap, (-pe, x0, x1, pv))
            total += pv
            if math.isinf(pe):
                bad += 1
            else:
                total_err += pe
    if not bad:
        total = math.fsum(v for *_, v in heap)
        total_err = math.fsum(-e for e, *_ in heap)
        if total_err <= 1e-6 * max(1.0, abs(total)) and not blows_up():
            return total  # close enough, though not to full precision
    warnings.warn("the integral doesn't converge, so it is undefined (nan)", RuntimeWarning, stacklevel=3)
    return math.nan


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
