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

    best, best_sse = None, math.inf
    starts = [p0, np.full(k, 0.5), np.full(k, 2.0), np.full(k, -1.0), np.full(k, 0.1)]
    for start in starts:
        try:
            p, sse = _levenberg_marquardt(model, X, Y, start)
        except (FloatingPointError, np.linalg.LinAlgError, ValueError, OverflowError):
            continue
        if sse < best_sse:
            best, best_sse = p, sse
    if best is None:
        raise ValueError("regression did not converge; try passing guess={...}")
    return Fit(model, names, best, X, Y)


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
        flat = np.array([float(model(float(v), *p)) for v in np.ravel(x)])
        return flat.reshape(x.shape)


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


def _levenberg_marquardt(model, X, Y, p0, max_iter: int = 300):
    p = np.asarray(p0, dtype=float).copy()
    lam = 1e-3

    def sse_of(p):
        with np.errstate(all="ignore"):
            r = Y - _evaluate(model, X, p)
            s = float(np.dot(r, r))
        return s if math.isfinite(s) else math.inf, r

    sse, r = sse_of(p)
    if not math.isfinite(sse):
        raise ValueError("model is undefined at the initial guess")
    for _ in range(max_iter):
        J = np.empty((len(X), len(p)))
        for i in range(len(p)):
            h = 1e-6 * max(1.0, abs(p[i]))
            dp = p.copy()
            dp[i] += h
            J[:, i] = (_evaluate(model, X, dp) - (Y - r)) / h
        if not np.all(np.isfinite(J)):
            raise ValueError("non-finite Jacobian")
        A = J.T @ J
        g = J.T @ r
        improved = False
        for _ in range(20):
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), g)
            new_sse, new_r = sse_of(p + step)
            if new_sse < sse:
                p, sse, r = p + step, new_sse, new_r
                lam = max(lam / 3, 1e-12)
                improved = True
                break
            lam *= 4
        if not improved or np.max(np.abs(step)) < 1e-12 * (1 + np.max(np.abs(p))):
            break
    return p, sse
