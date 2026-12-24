"""Random numbers (stable per cell inside 3odesic; see :mod:`threo._rng`)."""

from __future__ import annotations

from typing import Any

import numpy as np

from ._rng import generator


def unirandom(n: int = 1, a: float = 0.0, b: float = 1.0, *, seed: int | None = None):
    """``n`` uniformly random numbers in ``[a, b)``. Returns a numpy array (a float if n is None)."""
    g = generator(seed)
    if n is None:
        return float(g.uniform(a, b))
    return g.uniform(a, b, int(n))


def normrandom(n: int = 1, mu: float = 0.0, sigma: float = 1.0, *, seed: int | None = None):
    """``n`` normally distributed random numbers with mean ``mu`` and standard deviation ``sigma``."""
    g = generator(seed)
    if n is None:
        return float(g.normal(mu, sigma))
    return g.normal(mu, sigma, int(n))


def randint(n: int = 1, a: int = 0, b: int = 10, *, seed: int | None = None):
    """``n`` random integers from ``a`` to ``b`` inclusive."""
    g = generator(seed)
    if n is None:
        return int(g.integers(a, b, endpoint=True))
    return g.integers(a, b, size=int(n), endpoint=True)


def choice(items: Any, n: int | None = None, *, replace: bool = True, seed: int | None = None):
    """Pick one random element of ``items`` (or a list of ``n`` of them)."""
    g = generator(seed)
    seq = list(items)
    if not seq:
        raise ValueError("choice() of an empty list")
    if n is None:
        return seq[int(g.integers(len(seq)))]
    idx = g.choice(len(seq), size=int(n), replace=replace)
    picked = [seq[i] for i in idx]
    return _like(items, picked)


def shuffle(items: Any, *, seed: int | None = None):
    """A shuffled copy of ``items`` (the original is left alone)."""
    g = generator(seed)
    seq = list(items)
    order = g.permutation(len(seq))
    return _like(items, [seq[i] for i in order])


def _like(original: Any, values: list):
    from .geometry import PointArray

    if isinstance(original, PointArray):
        return PointArray.from_points(values)
    if isinstance(original, np.ndarray):
        return np.asarray(values, dtype=original.dtype)
    if isinstance(original, tuple):
        return tuple(values)
    return values
