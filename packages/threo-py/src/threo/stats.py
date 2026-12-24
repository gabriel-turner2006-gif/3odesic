"""Statistics, modelled on Desmos's statistics functions.

``stdev``/``var``/``cov`` are *sample* statistics (divide by n-1); the ``p`` variants are
population statistics, as in Desmos.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ._util import as_float_array


def _points(x: Any):
    from .geometry import Point, PointArray

    if isinstance(x, PointArray):
        return x._data
    if isinstance(x, (list, tuple)) and x and all(isinstance(p, Point) for p in x):
        return np.array([[p.x, p.y] for p in x], dtype=float)
    return None


def mean(items: Any):
    """Arithmetic mean. The mean of a list of points is their centroid (a point)."""
    pts = _points(items)
    if pts is not None:
        from .geometry import Point

        m = pts.mean(axis=0)
        return Point(float(m[0]), float(m[1]))
    return float(np.mean(as_float_array(items)))


def median(items: Any) -> float:
    """The middle value (the mean of the two middle values for an even count)."""
    return float(np.median(as_float_array(items)))


def quantile(items: Any, p: float):
    """The p-th quantile (0 ≤ p ≤ 1), with linear interpolation."""
    return _float_or_array(np.quantile(as_float_array(items), p))


def quartile(items: Any, q: int) -> float:
    """Quartile q (0 = min, 1 = Q1, 2 = median, 3 = Q3, 4 = max)."""
    if q not in (0, 1, 2, 3, 4):
        raise ValueError("quartile q must be 0, 1, 2, 3 or 4")
    return float(np.quantile(as_float_array(items), q / 4))


def stdev(items: Any) -> float:
    """Sample standard deviation (n-1)."""
    return float(np.std(as_float_array(items), ddof=1))


def stdevp(items: Any) -> float:
    """Population standard deviation (n)."""
    return float(np.std(as_float_array(items), ddof=0))


stddev = stdev
stddevp = stdevp


def var(items: Any) -> float:
    """Sample variance (n-1)."""
    return float(np.var(as_float_array(items), ddof=1))


def varp(items: Any) -> float:
    """Population variance (n)."""
    return float(np.var(as_float_array(items), ddof=0))


def mad(items: Any) -> float:
    """Mean absolute deviation from the mean."""
    a = as_float_array(items)
    return float(np.mean(np.abs(a - a.mean())))


def cov(x: Any, y: Any) -> float:
    """Sample covariance."""
    a, b = as_float_array(x), as_float_array(y)
    _same_len(a, b)
    return float(np.sum((a - a.mean()) * (b - b.mean())) / (len(a) - 1))


def covp(x: Any, y: Any) -> float:
    """Population covariance."""
    a, b = as_float_array(x), as_float_array(y)
    _same_len(a, b)
    return float(np.mean((a - a.mean()) * (b - b.mean())))


def corr(x: Any, y: Any) -> float:
    """Pearson correlation coefficient."""
    a, b = as_float_array(x), as_float_array(y)
    _same_len(a, b)
    da, db = a - a.mean(), b - b.mean()
    return float(np.sum(da * db) / np.sqrt(np.sum(da**2) * np.sum(db**2)))


def spearman(x: Any, y: Any) -> float:
    """Spearman rank correlation (average ranks for ties)."""
    a, b = as_float_array(x), as_float_array(y)
    _same_len(a, b)
    return corr(_rank(a), _rank(b))


def _rank(a: np.ndarray) -> np.ndarray:
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), dtype=float)
    sa = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sa[j + 1] == sa[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def stats(items: Any) -> dict:
    """Five-number summary: min, Q1, median, Q3, max."""
    a = as_float_array(items)
    q = np.quantile(a, [0, 0.25, 0.5, 0.75, 1])
    return {
        "min": float(q[0]),
        "q1": float(q[1]),
        "median": float(q[2]),
        "q3": float(q[3]),
        "max": float(q[4]),
    }


def _same_len(a, b):
    if len(a) != len(b):
        raise ValueError(f"lists must be the same length ({len(a)} vs {len(b)})")


def _float_or_array(v):
    return float(v) if np.ndim(v) == 0 else v
