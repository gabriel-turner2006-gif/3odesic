"""Numerical calculus: derivatives, integrals, sums and products (Desmos's d/dx, ∫, ∑, ∏)."""

from __future__ import annotations

import heapq
import math
import warnings
from collections import OrderedDict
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
        return np.array([_f_at(f, float(v)) for v in xs])


def _f_at(f: Callable, x: float) -> float:
    """f(x), with nan where it is undefined (1/0, √ of a negative, overflow): an integral treats
    those like numpy's inf and nan, and looks closer."""
    try:
        with np.errstate(all="ignore"):
            return float(f(x))
    except (ArithmeticError, ValueError):
        return math.nan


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


def integral(f: Callable, a: float, b: float, *, tol: float = 1e-10):
    """∫ f(x) dx from a to b (adaptive Gauss–Kronrod; infinite limits are allowed).

    ``f`` takes one variable. To integrate F(x, u) over u, hold x still with a lambda:
    ``integral(lambda u: F(x, u), a, b)``. If x is a list of values (an array), so is the answer.

    An integral that doesn't converge, like 1/x from 0 to 1, is undefined (nan), as in Desmos.
    """
    a, b = float(a), float(b)
    if math.isnan(a) or math.isnan(b):
        return math.nan
    if a == b:
        return 0.0
    shape = _shape_at(f, a, b)
    if math.prod(shape) == 1:  # a number (or an array of one, as scipy's densities give)
        return _integral(f, a, b, tol)
    part = _parts(f, shape)
    out = np.empty(shape)
    for i in np.ndindex(shape):
        out[i] = _integral(part(i), a, b, tol)
    return out


def _shape_at(f: Callable, a: float, b: float) -> tuple[int, ...]:
    """The shape of f at one number between a and b: () unless f uses an array from outside, like
    x in ``lambda u: F(x, u)``. That has to be known before f is given many points at once, or an
    x of as many values would be paired off with them, one point each."""
    if math.isinf(a) or math.isinf(b):
        x = 0.4142 if math.isinf(a) and math.isinf(b) else a + math.copysign(0.4142, b) if math.isinf(b) \
            else b + math.copysign(0.4142, a)
    else:
        x = a + 0.4142 * (b - a)
    try:
        with np.errstate(all="ignore"):
            return np.shape(f(x))
    except Exception:
        return ()  # undefined here, or not a function of one number: integrating it will tell


def _parts(f: Callable, shape: tuple[int, ...]) -> Callable:
    """For an f whose values are arrays: part(i) is the function that gives their i-th number.

    f works out all of them each time, so its last answers are kept: the parts mostly ask for
    the same points."""
    seen: OrderedDict[bytes, np.ndarray] = OrderedDict()
    keep = max(1, int(32e6 / (8 * 15 * math.prod(shape))))  # at most about 32 MB

    def at(u: float) -> np.ndarray:
        try:
            y = np.asarray(f(u), dtype=float)
        except (ArithmeticError, ValueError):
            y = np.asarray(math.nan)
        return np.broadcast_to(y, shape)

    def values(us: np.ndarray) -> np.ndarray:
        key = us.tobytes()
        if key in seen:
            seen.move_to_end(key)
            return seen[key]
        want = us.shape + shape
        try:  # the points on axes of their own, so that each meets every value of the array
            out = np.asarray(f(us.reshape(us.shape + (1,) * len(shape))), dtype=float)
        except Exception:
            out = None
        if out is None or out.shape != want:
            out = np.array([at(float(u)) for u in us.ravel()]).reshape(want)
        seen[key] = out
        if len(seen) > keep:
            seen.popitem(last=False)
        return out

    return lambda i: lambda u: values(np.asarray(u, dtype=float))[(..., *i)]


def _integral(f: Callable, a: float, b: float, tol: float) -> float:
    """The integral of an f whose values are numbers."""
    sign = 1.0
    if a > b:
        a, b, sign = b, a, -1.0
    if math.isinf(a) or math.isinf(b):
        # substitute x = t / (1 - t²) on (-1, 1)
        g = lambda t: f(t / (1 - t * t)) * (1 + t * t) / (1 - t * t) ** 2
        ta = -1.0 if math.isinf(a) else _inv_sub(a)
        tb = 1.0 if math.isinf(b) else _inv_sub(b)
        return sign * _adaptive(g, ta, tb, tol)
    return sign * _adaptive(f, a, b, tol)


def _adaptive(f: Callable, a: float, b: float, tol: float, budget: int = 2000) -> float:
    """Split the piece with the largest error estimate until the total error is small.

    Next to a singular point the pieces get narrow. There the point is found and made the end
    of a piece, and ``f`` is checked against a power law out from it, f ≈ A·|x − c|^-p: from
    p ≥ 1 the integral diverges (1/x, tan at π/2), and below 1 the rest of the way to the point
    is integrated by the law (x^-0.9, 1/√|x − 0.3|), going closer while p still drifts. If the
    error can't be made small within ``budget`` splits (or floats can't do better), the answer
    keeps only the digits it is sure of, and if it isn't close at all, it is undefined."""
    span = b - a

    def piece(lo: float, hi: float) -> tuple[float, float]:
        val, err = _gk15(f, lo, hi)
        if not (math.isfinite(val) and math.isfinite(err)):
            return 0.0, math.inf  # infinite or undefined here: it has to be split
        return val, err

    def size(x: float) -> float:
        y = _f_at(f, x)
        return abs(y) if math.isfinite(y) else math.inf

    def side(c: float, out: float, step: float) -> tuple[list[float], float, float] | None:
        """Local exponents p of |f| ≈ A·d^-p at distances step, 2·step, 4·step, 8·step out from c,
        with the nearest distance and value."""
        ds, ys = [], []
        for k in range(4):
            x = c + out * step * 2**k
            if not a <= x <= b:
                return None
            y = _f_at(f, x)
            if not math.isfinite(y) or y == 0:
                return None
            ds.append(abs(x - c))
            ys.append(y)
        if len({y > 0 for y in ys}) > 1 or min(ds) == 0:
            return None
        return [math.log(abs(ys[i] / ys[i + 1])) / math.log(ds[i + 1] / ds[i]) for i in range(3)], ds[0], ys[0]

    def power_law(lo: float, hi: float) -> tuple[str, float, float, float, bool] | None:
        """("pole", …) or ("tail", the piece's integral, its error, the end, whether going closer
        to the end would make it better) if f follows a power law out from the end of this narrow
        piece that it grows towards; None if it doesn't (yet)."""
        w = hi - lo
        # at float resolution a pole between two numbers looks slightly less than 1/d
        coarse = w <= 64 * math.ulp(max(abs(lo), abs(hi)))
        ends = ((side(lo, 1.0, w), lo, 1.0), (side(hi, -1.0, w), hi, -1.0))
        got = [(g, c, out) for g, c, out in ends if g is not None]
        if not got:
            return None
        (ps, d0, y0), c, out = max(got, key=lambda g: g[0][0][0])
        spread, p = max(ps) - min(ps), ps[0]
        # the law has to hold all the way: f at the end is as big as the law says one number away
        # (or infinite). 1/(x + 1e-16) looks like 1/x until 1e-16, then stops growing
        yc, r = size(c), abs(math.nextafter(c, c + out) - c)
        if math.isfinite(yc) and math.log(yc) + math.log(1e3) < math.log(abs(y0)) + p * (math.log(d0) - math.log(r)):
            return None
        # exponents are good to about 1e-15 when f follows the law, so 1 - 1e-12 is still below 1
        if spread <= 1e-6 and p >= 1 - 1e-12 or coarse and min(ps) >= 0.98 and spread < 0.05:
            return "pole", 0.0, 0.0, c, False
        if spread > 1e-6 or p >= 1:
            return None
        tail = abs(y0) * d0**p * w ** (1 - p) / (1 - p)
        # p is still drifting a little (x^-0.99·(1 + x^0.1)), and the tail moves by δp/(1 - p) of
        # itself: the drift left to go is taken as 8 times the drift seen over these two octaves.
        # Once the drift is down to rounding, going closer doesn't help
        err = tail * (8 * spread + 1e-15) / (1 - p)
        return "tail", math.copysign(tail, y0), err, c, spread > 1e-14

    def peak(lo: float, hi: float) -> float | None:
        """Where |f| is largest inside the piece, if it is clearly larger there than at the ends:
        a singular point (found to the nearest number, as f is computed with floats)."""
        ends = max(size(lo), size(hi))
        if math.isinf(ends):
            return None  # singular at an end already
        l, h = lo, hi
        for _ in range(200):
            if h - l <= 8 * math.ulp(max(abs(l), abs(h))):
                break
            m1, m2 = l + (h - l) / 3, h - (h - l) / 3
            if size(m1) < size(m2):
                l = m1
            else:
                h = m2
        xs = [l]
        while xs[-1] < h and len(xs) < 32:  # the last few numbers, every one of them
            xs.append(math.nextafter(xs[-1], math.inf))
        c = max(xs, key=size)
        if not lo < c < hi or size(c) <= 2 * ends:
            return None
        return c

    val, err = piece(a, b)
    heap = [(-err, a, b, val)]
    total_err, bad = (err if math.isfinite(err) else 0.0), (0 if math.isfinite(err) else 1)
    total = val
    # pieces integrated by their power law: those that get better closer to the end (and the
    # end), and those that are as good as floats allow
    tails: dict[tuple[float, float], float] = {}
    settled: set[tuple[float, float]] = set()
    pole = False
    for _ in range(budget):
        if not bad and total_err <= max(tol, 1e-12 * abs(total)):
            return math.fsum(v for *_, v in heap)
        e, lo, hi, v = heapq.heappop(heap)
        total -= v
        if math.isinf(e):
            bad -= 1
        else:
            total_err += e  # e is the negated error
        cut = (lo + hi) / 2
        if (lo, hi) in settled:
            heapq.heappush(heap, (e, lo, hi, v))  # the worst piece can't get any better
            break
        if (lo, hi) in tails:
            # the law wasn't followed closely enough: go 8 octaves closer, where it is followed
            # more closely, and integrate the rest as usual
            c = tails.pop((lo, hi))
            cut = c + ((hi if c == lo else lo) - c) / 256
        elif hi - lo < 1e-9 * span:
            found = power_law(lo, hi)
            if found is not None:
                kind, tv, te, c, closer = found
                if kind == "pole":
                    pole = True
                    break
                heapq.heappush(heap, (-te, lo, hi, tv))  # integrated by the law
                if closer:
                    tails[(lo, hi)] = c
                else:
                    settled.add((lo, hi))
                total += tv
                total_err += te
                continue
            cut = peak(lo, hi) or cut  # split at the singular point, so that it is an end
        if not lo < cut < hi:  # the worst piece can't be split any finer
            heapq.heappush(heap, (e, lo, hi, v))
            bad += math.isinf(e)
            break
        for x0, x1 in ((lo, cut), (cut, hi)):
            pv, pe = piece(x0, x1)
            heapq.heappush(heap, (-pe, x0, x1, pv))
            total += pv
            if math.isinf(pe):
                bad += 1
            else:
                total_err += pe
    if not pole:
        total = math.fsum(v for *_, v in heap)
        total_err = math.fsum(-e for e, *_ in heap)
        if not bad and total_err <= 1e-4 * max(1.0, abs(total)):
            # close enough, though not to full precision: show only the digits it is sure of
            return round(total, -math.floor(math.log10(100 * total_err))) if total_err > 0 else total
    warnings.warn("the integral doesn't converge, so it is undefined (nan)", RuntimeWarning, stacklevel=4)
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
