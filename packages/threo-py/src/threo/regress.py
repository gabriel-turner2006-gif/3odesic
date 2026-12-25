"""Regression: fit any Python model to data, like Desmos's ``y1 ~ m x1 + b``.

    fit = threo.regress(lambda x, m, b: m * x + b, X, Y)
    fit.m, fit.b, fit.r2      # parameters and R²
    fit(3.0)                  # evaluate the fitted model
    threo.plot(fit)           # draw it

The first argument of the model is the independent variable; the rest are parameters to fit.
Models linear in their parameters are solved exactly by least squares; anything else uses
Levenberg–Marquardt with a few restarts.
"""

from __future__ import annotations

import inspect
import math
import warnings
from collections.abc import Callable
from typing import Any

import numpy as np

from ._util import as_float_array, fmt_num


class Fit:
    """The result of a regression. Callable, plottable, and its parameters are attributes."""

    def __init__(self, model: Callable, names: list[str], values: np.ndarray, x: np.ndarray, y: np.ndarray):
        self.model = model
        self.names = names
        self.values = np.asarray(values, dtype=float)
        pred = self(x)
        self.residuals = y - pred
        ss_res = float(np.sum(self.residuals**2))
        ss_tot = float(np.sum((y - y.mean()) ** 2))
        self.r2 = 1 - ss_res / ss_tot if ss_tot > 0 else (1.0 if ss_res == 0 else 0.0)
        self.rmse = math.sqrt(ss_res / len(y)) if len(y) else math.nan

    @property
    def params(self) -> dict[str, float]:
        return {n: float(v) for n, v in zip(self.names, self.values)}

    def __getattr__(self, name: str) -> float:
        names = self.__dict__.get("names", [])
        if name in names:
            return float(self.__dict__["values"][names.index(name)])
        raise AttributeError(name)

    def __call__(self, x: Any):
        return _evaluate(self.model, np.asarray(x, dtype=float), self.values)

    predict = __call__

    def __repr__(self) -> str:
        ps = ", ".join(f"{n} = {fmt_num(v, 6)}" for n, v in zip(self.names, self.values))
        return f"Fit({ps}; R² = {fmt_num(self.r2, 6)})"


def regress(model: Callable, x: Any, y: Any, guess: dict[str, float] | list[float] | None = None) -> Fit:
    """Fit ``model(x, *params)`` to the data by least squares."""
    names = _param_names(model)
    X, Y = as_float_array(x, "x"), as_float_array(y, "y")
    if len(X) != len(Y):
        raise ValueError(f"x and y must be the same length ({len(X)} vs {len(Y)})")
    ok = np.isfinite(X) & np.isfinite(Y)
    X, Y = X[ok], Y[ok]
    k = len(names)
    if k == 0:
        return Fit(model, [], np.array([]), X, Y)
    if len(X) < k:
        raise ValueError(f"need at least {k} data points to fit {k} parameters")

    p0 = _initial(guess, names)
    linear = _linear_design(model, X, k)
    if linear is not None:
        f0, J = linear
        sol, *_ = np.linalg.lstsq(J, Y - f0, rcond=None)
        return Fit(model, names, sol, X, Y)

    found: list[tuple[float, np.ndarray]] = []

    def refine(starts, max_iter: int = 200) -> None:
        for start in starts:
            try:
                found.append(_levenberg_marquardt(model, X, Y, start, max_iter)[::-1])
            except (FloatingPointError, np.linalg.LinAlgError, ValueError, OverflowError):
                continue

    ss_tot = float(np.sum((Y - Y.mean()) ** 2))
    key = _memory_key(model, names)
    last = _LAST.get(key) if guess is None and key is not None else None
    if last is not None:
        # the same model again (a data point was dragged): start where the last fit ended,
        # and if it fits about as well as it did, that is the answer
        refine([last[0]])
        if found and ss_tot > 0 and 1 - found[0][0] / ss_tot >= last[1] - 0.02:
            return _remember(key, Fit(model, names, _tidy(model, X, found[0][1]), X, Y))
    refine([p0, np.full(k, 0.5), np.full(k, 2.0), np.full(k, -1.0), np.full(k, 0.1)], max_iter=100)
    best_sse = min((sse for sse, _ in found), default=math.inf)
    if best_sse > 1e-3 * ss_tot:
        # Not a close fit. Models like a sin(b x + c) + d have many local minima, so scan the
        # parameters that enter nonlinearly (b and c) and refine the best starting points.
        base = min(found, key=lambda f: f[0])[1] if found else p0
        refine(_scan_starts(model, X, Y, base))
    if not found:
        raise ValueError("regression did not converge; try passing guess={...}")
    return _remember(key, Fit(model, names, _tidy(model, X, _nicest(found, ss_tot)), X, Y))


# The last fit of each model (by its code), so re-fitting after a small change to the data starts
# from the answer instead of searching again.
_LAST: dict[Any, tuple[np.ndarray, float]] = {}


def _memory_key(model, names: list[str]):
    # a function defined in a cell is wrapped (threo.fn) so that it can do math: its code is
    # the original's
    code = getattr(inspect.unwrap(model), "__code__", None)
    if code is None:
        return None
    key = (code, tuple(names))
    try:
        hash(key)
    except TypeError:
        return None
    return key


def _remember(key, fit: Fit) -> Fit:
    if key is not None:
        if len(_LAST) > 64:
            _LAST.clear()
        _LAST[key] = (fit.values.copy(), fit.r2)
    return fit


def linreg(x: Any, y: Any) -> Fit:
    """Line of best fit ``m x + b``."""
    return regress(lambda x, m, b: m * x + b, x, y)


def polyreg(x: Any, y: Any, degree: int = 2) -> Fit:
    """Polynomial of the given degree: ``a0 + a1 x + a2 x² + …``."""
    names = [f"a{i}" for i in range(degree + 1)]

    def model(x, *a):
        x = np.asarray(x, dtype=float)
        return sum(c * x**i for i, c in enumerate(a))

    model.__threo_params__ = names  # type: ignore[attr-defined]
    return regress(model, x, y)


def expreg(x: Any, y: Any) -> Fit:
    """Exponential model ``a e^(b x)`` (initial guess from a log-linear fit)."""
    X, Y = as_float_array(x), as_float_array(y)
    guess = None
    pos = Y > 0
    if pos.sum() >= 2:
        b, ln_a = np.polyfit(X[pos], np.log(Y[pos]), 1)
        guess = {"a": float(np.exp(ln_a)), "b": float(b)}
    return regress(lambda x, a, b: a * np.exp(b * x), X, Y, guess=guess)


def logreg(x: Any, y: Any) -> Fit:
    """Logarithmic model ``a + b ln(x)``."""
    return regress(lambda x, a, b: a + b * np.log(x), x, y)


def powreg(x: Any, y: Any) -> Fit:
    """Power model ``a x^b`` (initial guess from a log-log fit)."""
    X, Y = as_float_array(x), as_float_array(y)
    guess = None
    pos = (X > 0) & (Y > 0)
    if pos.sum() >= 2:
        b, ln_a = np.polyfit(np.log(X[pos]), np.log(Y[pos]), 1)
        guess = {"a": float(np.exp(ln_a)), "b": float(b)}
    return regress(lambda x, a, b: a * np.power(x, b), X, Y, guess=guess)


# --------------------------------------------------------------------------------------------


def _param_names(model: Callable) -> list[str]:
    explicit = getattr(model, "__threo_params__", None)
    if explicit is not None:
        return list(explicit)
    params = list(inspect.signature(model).parameters.values())
    if not params:
        raise ValueError("the model needs at least one argument (the x variable)")
    return [p.name for p in params[1:]]


def _initial(guess, names) -> np.ndarray:
    if guess is None:
        return np.ones(len(names))
    if isinstance(guess, dict):
        return np.array([float(guess.get(n, 1.0)) for n in names])
    return np.asarray(guess, dtype=float)


def _evaluate(model: Callable, x: np.ndarray, p: np.ndarray) -> np.ndarray:
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            out = np.asarray(model(x, *p), dtype=float)
            if out.shape == x.shape:
                return out
            if out.ndim == 0:
                return np.full(x.shape, float(out))
        except Exception:
            pass
        flat = np.array([_at_point(model, float(v), p) for v in np.ravel(x)])
        return flat.reshape(x.shape)


def _at_point(model: Callable, x: float, p: np.ndarray) -> float:
    """The model at one x, nan where it is undefined for these parameters (math.exp overflowing
    while a scan tries a large rate, say): that candidate fits badly rather than stopping the fit."""
    try:
        return float(model(x, *p))
    except (ArithmeticError, ValueError):
        return math.nan


def _linear_design(model, X, k):
    """If the model is linear in its parameters, return (f(x; 0), Jacobian)."""
    try:
        f0 = _evaluate(model, X, np.zeros(k))
        J = np.column_stack([_evaluate(model, X, np.eye(k)[i]) - f0 for i in range(k)])
        if not (np.all(np.isfinite(f0)) and np.all(np.isfinite(J))):
            return None
        rng = np.random.default_rng(7)
        for _ in range(2):
            p = rng.normal(0, 3, k)
            if not np.allclose(_evaluate(model, X, p), f0 + J @ p, rtol=1e-7, atol=1e-9):
                return None
        return f0, J
    except Exception:
        return None


def _levenberg_marquardt(model, X, Y, p0, max_iter: int = 200):
    p = np.asarray(p0, dtype=float).copy()
    k = len(p)
    lam = 1e-3
    vectorized = True

    def sse_of(p):
        with np.errstate(all="ignore"):
            r = Y - _evaluate(model, X, p)
            s = float(np.dot(r, r))
        return s if math.isfinite(s) else math.inf, r

    def jacobian(p, f):
        nonlocal vectorized
        h = 1e-6 * np.maximum(1.0, np.abs(p))
        if vectorized:  # every nudged parameter set in one call
            cols = [np.full((1, k), v) for v in p]
            for i in range(k):
                cols[i] = cols[i].copy()
                cols[i][0, i] += h[i]
            out = _broadcast(model, X, cols)
            if out is not None and out.shape == (len(X), k):
                return (out - f[:, None]) / h
            vectorized = False
        J = np.empty((len(X), k))
        for i in range(k):
            dp = p.copy()
            dp[i] += h[i]
            J[:, i] = (_evaluate(model, X, dp) - f) / h[i]
        return J

    sse, r = sse_of(p)
    if not math.isfinite(sse):
        raise ValueError("model is undefined at the initial guess")
    scale = float(np.dot(Y - Y.mean(), Y - Y.mean())) or 1.0
    stalled = 0
    for _ in range(max_iter):
        J = jacobian(p, Y - r)
        if not np.all(np.isfinite(J)):
            raise ValueError("non-finite Jacobian")
        A = J.T @ J
        g = J.T @ r
        improved = False
        for _ in range(20):
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), g)
            new_sse, new_r = sse_of(p + step)
            if new_sse < sse:
                gain = sse - new_sse
                p, sse, r = p + step, new_sse, new_r
                lam = max(lam / 3, 1e-12)
                improved = True
                break
            lam *= 4
        if not improved or np.max(np.abs(step)) < 1e-12 * (1 + np.max(np.abs(p))) or sse < 1e-28 * scale:
            break
        # creeping along: no longer worth the time
        stalled = stalled + 1 if gain < 1e-10 * scale else 0
        if stalled >= 5:
            break
    return p, sse


def _nicest(found: list[tuple[float, np.ndarray]], scale: float) -> np.ndarray:
    """The best fit; among fits that are equally good (a sine can be written several ways),
    the one with the fewest negative and the smallest parameters."""
    best = min(sse for sse, _ in found)
    ties = [p for sse, p in found if sse <= best * (1 + 1e-7) + 1e-12 * scale]
    return min(ties, key=lambda p: (int(np.sum(p < 0)), float(np.sum(np.abs(p)))))


def _tidy(model, X, p: np.ndarray) -> np.ndarray:
    """The same curve written the way people expect: angles in (-π, π], and as few negative
    parameters as an identity allows (2 sin(-3x + 2.84) is 2 sin(3x + 0.3))."""
    pred = _evaluate(model, X, p)
    tol = 1e-9 * (1 + float(np.max(np.abs(pred)))) if len(pred) else 1e-9

    def same(q: np.ndarray) -> bool:
        return bool(np.allclose(_evaluate(model, X, q), pred, rtol=1e-9, atol=tol))

    def wrapped(q: np.ndarray) -> np.ndarray:
        q = q.copy()
        for i, v in enumerate(q):
            if abs(v) > math.pi:
                r = q.copy()
                r[i] = math.remainder(v, 2 * math.pi)
                if same(r):
                    q = r
        return q

    def rank(q: np.ndarray) -> tuple[int, float]:
        return int(np.sum(q < 0)), float(np.sum(np.abs(q)))

    p = wrapped(np.asarray(p, dtype=float))
    negative = [i for i in range(len(p)) if p[i] < 0]
    if not negative or len(negative) > 4:
        return p
    best = p
    for mask in range(1, 2 ** len(negative)):
        flip = [negative[b] for b in range(len(negative)) if mask >> b & 1]
        base = p.copy()
        base[flip] = -base[flip]
        options = [base]
        for j in range(len(p)):  # a sign change can be paid for by half a turn elsewhere
            if j in flip:
                continue
            for v in (base[j] + math.pi, math.pi - base[j], base[j] - math.pi):
                q = base.copy()
                q[j] = v
                options.append(q)
        for q in options:
            q = wrapped(q) if same(q) else None
            if q is not None and rank(q) < rank(best):
                best = q
    return best


def _broadcast(model, X: np.ndarray, p: list) -> np.ndarray | None:
    """The model at many parameter values at once (one per column), or None if it can't."""
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            out = np.asarray(model(X[:, None], *p), dtype=float)
        except Exception:
            return None
    return out


def _scan_starts(model, X: np.ndarray, Y: np.ndarray, base: np.ndarray, keep: int = 4) -> list[np.ndarray]:
    """Starting points for parameters the model is nonlinear in: each one scanned over a wide
    range of sizes, and finely over frequencies the data can show, with the parameters the
    model is linear in solved exactly at every value."""
    k = len(base)
    rng = np.random.default_rng(11)
    linear = []
    for i in range(k):  # is the model a straight line in parameter i?
        ok = True
        for _ in range(2):
            p = base + rng.normal(0, 1, k)
            vals = []
            for t in (-1.0, 0.5, 2.0):
                q = p.copy()
                q[i] = t
                vals.append(_evaluate(model, X, q))
            middle = vals[0] + (vals[2] - vals[0]) * 0.5  # where a straight line would be at 0.5
            if not (np.all(np.isfinite(vals)) and np.allclose(vals[1], middle, rtol=1e-7, atol=1e-9)):
                ok = False
                break
        if ok:
            linear.append(i)
    nonlinear = [i for i in range(k) if i not in linear]
    if not nonlinear:
        return []
    span = float(np.ptp(X)) or 1.0
    sizes = 10 ** np.linspace(-2, 2, 41)
    # a frequency every quarter of the spacing a sine's fit can tell apart, up to the data's limit
    freqs = np.arange(1, 241) * (math.pi / (2 * span))
    freqs = freqs[freqs <= math.pi * len(X) / span]
    grid = np.unique(np.concatenate([sizes, freqs]))
    grid = np.concatenate([grid, -grid, [0.0]])
    sses, params, values = [], [], []
    for shift in (0.0, 1.0):  # a second guess for the others, in case the first hides the minimum
        ctx = base.copy()
        ctx[nonlinear] += shift
        for i in nonlinear:
            got = _solve_linear(model, X, Y, ctx, i, grid, linear)
            if got is not None:
                sses.append(got[0])
                params.append(got[1])
                values.append(grid)
    if not sses:
        return []
    sse, P, V = np.concatenate(sses), np.concatenate(params), np.concatenate(values)
    order = np.argsort(np.where(np.isfinite(sse), sse, np.inf))
    # the best few with the scanned value positive and the best few with it negative: a sine
    # fits as well with b or -b, and the fit with b > 0 is the one people expect
    starts: list[np.ndarray] = []
    for positive in (True, False):
        chosen = 0
        for j in order:
            if (V[j] >= 0) != positive or not np.isfinite(sse[j]):
                continue
            if not any(np.allclose(P[j], q, rtol=1e-3) for q in starts):
                starts.append(P[j].copy())
                chosen += 1
            if chosen == keep // 2:
                break
    return starts


def _solve_linear(model, X, Y, ctx, i, grid, linear) -> tuple[np.ndarray, np.ndarray] | None:
    """For each value of parameter i on the grid, the best linear parameters: the errors and the
    parameter sets, one row per grid value."""
    m = len(grid)

    def at(lin_values):  # model with parameter i over the grid: shape (n, m)
        p = [np.full((1, m), v) for v in ctx]
        p[i] = grid[None, :]
        for j, v in zip(linear, lin_values):
            p[j] = np.full((1, m), v)
        out = _broadcast(model, X, p)
        if out is None or out.shape != (len(X), m):
            out = np.column_stack([_evaluate(model, X, np.array([float(v[0, c]) for v in p])) for c in range(m)])
        return out

    L = len(linear)
    f0 = at([0.0] * L)
    target = Y[:, None] - f0
    P = np.tile(ctx, (m, 1))
    P[:, i] = grid
    with np.errstate(all="ignore"):
        if L:
            A = np.stack([at(np.eye(L)[j]) - f0 for j in range(L)], axis=-1)  # (n, m, L)
            AtA = np.einsum("nml,nmk->mlk", A, A) + 1e-12 * np.eye(L)
            Atb = np.einsum("nml,nm->ml", A, target)
            try:
                coef = np.linalg.solve(AtA, Atb[..., None])[..., 0]  # (m, L)
            except np.linalg.LinAlgError:
                return None
            target = target - np.einsum("nml,ml->nm", A, coef)
            P[:, linear] = coef
        sse = np.sum(target * target, axis=0)
    return sse, P
