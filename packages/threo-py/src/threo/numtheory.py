"""Number theory and the elementary functions Desmos has built in.

All functions broadcast over lists (numpy arrays), so ``threo.sin(X)`` works on a whole list.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

pi = math.pi
e = math.e
tau = math.tau
inf = math.inf

sin, cos, tan = np.sin, np.cos, np.tan
arcsin, arccos, arctan = np.arcsin, np.arccos, np.arctan
sinh, cosh, tanh = np.sinh, np.cosh, np.tanh
arcsinh, arccosh, arctanh = np.arcsinh, np.arccosh, np.arctanh
sqrt, exp, abs = np.sqrt, np.exp, np.abs  # noqa: A001
floor, ceil = np.floor, np.ceil
ln = np.log
arctan2 = np.arctan2


def log(x: Any, base: float = 10):
    """Logarithm, base 10 by default (as in Desmos). Use ``ln`` for the natural log."""
    if base == 10:
        return np.log10(x)
    return np.log(x) / np.log(base)


def sec(x):
    """Secant: 1 / cos(x)."""
    return 1 / np.cos(x)


def csc(x):
    """Cosecant: 1 / sin(x)."""
    return 1 / np.sin(x)


def cot(x):
    """Cotangent: 1 / tan(x)."""
    return 1 / np.tan(x)


def arcsec(x):
    """Inverse secant, in radians."""
    return np.arccos(1 / np.asarray(x, dtype=float))


def arccsc(x):
    """Inverse cosecant, in radians."""
    return np.arcsin(1 / np.asarray(x, dtype=float))


def arccot(x):
    """Inverse cotangent, in radians."""
    return np.arctan(1 / np.asarray(x, dtype=float))


def sign(x):
    """-1, 0 or 1: the sign of x."""
    return np.sign(x)


def round(x: Any, digits: int = 0):  # noqa: A001
    """Round half away from zero (as Desmos does), to ``digits`` decimal places."""
    f = 10.0**digits
    v = np.sign(x) * np.floor(np.abs(np.asarray(x, dtype=float)) * f + 0.5) / f
    if np.ndim(v) == 0:
        v = float(v)
        return int(v) if digits <= 0 else v
    return v


def mod(a: Any, b: Any):
    """Remainder with the sign of the divisor (Desmos/Python semantics): ``mod(-1, 3) == 2``."""
    return np.mod(a, b)


def gcd(*nums: Any) -> int:
    """Greatest common divisor of whole numbers (or of a list)."""
    vals = _ints(nums)
    out = 0
    for v in vals:
        out = math.gcd(out, v)
    return out


def lcm(*nums: Any) -> int:
    """Least common multiple of whole numbers (or of a list)."""
    vals = _ints(nums)
    out = 1
    for v in vals:
        out = out * v // math.gcd(out, v) if v else 0
    return builtins_abs(out)


def factorial(n: Any):
    """n! (uses the gamma function for non-integers)."""
    if np.ndim(n) == 0:
        n = float(n)
        if n.is_integer() and n >= 0:
            return math.factorial(int(n))
        return math.gamma(n + 1)
    return np.array([factorial(v) for v in np.asarray(n).ravel()]).reshape(np.shape(n))


def nCr(n: int, r: int) -> int:
    """Combinations: the number of ways to choose r of n things, order ignored."""
    return math.comb(int(n), int(r))


def nPr(n: int, r: int) -> int:
    """Permutations: the number of ordered ways to choose r of n things."""
    return math.perm(int(n), int(r))


def _ints(nums) -> list[int]:
    flat: list = []
    for v in nums:
        if isinstance(v, (list, tuple, np.ndarray)):
            flat.extend(np.asarray(v).ravel().tolist())
        else:
            flat.append(v)
    out = []
    for v in flat:
        if float(v) != int(v):
            raise ValueError("gcd/lcm need whole numbers")
        out.append(int(v))
    return out


def builtins_abs(v):
    return v if v >= 0 else -v
