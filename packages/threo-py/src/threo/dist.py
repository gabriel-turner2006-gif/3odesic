"""Probability distributions, modelled on Desmos's ``normaldist``, ``tdist``, ``binomialdist``,
``poissondist`` and ``uniformdist``. Pure numpy + math (no scipy), so they run everywhere.

Every distribution has ``.pdf(x)``, ``.cdf(x)`` / ``.cdf(a, b)``, ``.quantile(p)``,
``.random(n)``, ``.mean``, ``.var`` and ``.stdev``, and can be passed to ``threo.plot``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ._rng import generator
from ._util import fmt_num

_erf = np.vectorize(math.erf, otypes=[float])
_lgamma = np.vectorize(math.lgamma, otypes=[float])


def _out(v):
    v = np.asarray(v, dtype=float)
    return float(v) if v.ndim == 0 else v


class Distribution:
    """A probability distribution, as made by ``normaldist``, ``tdist``, ``binomialdist``,
    ``poissondist`` and ``uniformdist``. Plot it to draw its density (or bars, if discrete)."""

    discrete = False

    def pdf(self, x: Any):  # pragma: no cover - abstract
        """Density at ``x`` (for a discrete distribution, the probability of exactly ``x``)."""
        raise NotImplementedError

    def random(self, n: int | None = 1, *, seed: int | None = None):  # pragma: no cover - abstract
        """``n`` random draws (stable until you reroll, like every threo random function)."""
        raise NotImplementedError

    def _cdf(self, x: np.ndarray) -> np.ndarray:  # pragma: no cover - abstract
        raise NotImplementedError

    def cdf(self, a: Any, b: Any = None):
        """``cdf(x)`` = P(X ≤ x); ``cdf(a, b)`` = P(a ≤ X ≤ b)."""
        if b is None:
            return _out(self._cdf(np.asarray(a, dtype=float)))
        lo = np.asarray(a, dtype=float)
        if self.discrete:
            lo = np.ceil(lo) - 1
        return _out(self._cdf(np.asarray(b, dtype=float)) - self._cdf(lo))

    def quantile(self, p: Any):
        """Inverse CDF: the smallest x with cdf(x) ≥ p."""
        ps = np.atleast_1d(np.asarray(p, dtype=float))
        out = np.array([self._quantile1(q) for q in ps])
        return float(out[0]) if np.ndim(p) == 0 else out

    def _quantile1(self, p: float) -> float:
        if not 0 <= p <= 1:
            return math.nan
        lo, hi = self._support_hint()
        while self._cdf(np.array(lo)) > p:
            lo -= (hi - lo) + 1
        while self._cdf(np.array(hi)) < p:
            hi += (hi - lo) + 1
        if self.discrete:
            k = math.floor(lo)
            while self._cdf(np.array(float(k))) < p:
                k += 1
            return float(k)
        for _ in range(200):
            mid = (lo + hi) / 2
            if self._cdf(np.array(mid)) < p:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def _support_hint(self) -> tuple[float, float]:
        s = self.stdev if math.isfinite(self.stdev) else 1.0
        return self.mean - 10 * s, self.mean + 10 * s

    @property
    def stdev(self) -> float:
        return math.sqrt(self.var)

    @property
    def mean(self) -> float:  # pragma: no cover - abstract
        raise NotImplementedError

    @property
    def var(self) -> float:  # pragma: no cover - abstract
        raise NotImplementedError

    def plot_domain(self) -> tuple[float, float]:
        lo, hi = self._support_hint()
        s = self.stdev if math.isfinite(self.stdev) else 1.0
        return max(lo, self.mean - 6 * s), min(hi, self.mean + 6 * s)


class Normal(Distribution):
    def __init__(self, mu: float = 0.0, sigma: float = 1.0):
        if sigma <= 0:
            raise ValueError("normaldist: sigma must be positive")
        self.mu, self.sigma = float(mu), float(sigma)

    def pdf(self, x):
        z = (np.asarray(x, dtype=float) - self.mu) / self.sigma
        return _out(np.exp(-0.5 * z * z) / (self.sigma * math.sqrt(2 * math.pi)))

    def _cdf(self, x):
        return 0.5 * (1 + _erf((x - self.mu) / (self.sigma * math.sqrt(2))))

    def random(self, n: int | None = 1, *, seed: int | None = None):
        g = generator(seed)
        return float(g.normal(self.mu, self.sigma)) if n is None else g.normal(self.mu, self.sigma, int(n))

    @property
    def mean(self):
        return self.mu

    @property
    def var(self):
        return self.sigma**2

    def __repr__(self):
        return f"normaldist({fmt_num(self.mu)}, {fmt_num(self.sigma)})"


class StudentT(Distribution):
    def __init__(self, nu: float):
        if nu <= 0:
            raise ValueError("tdist: degrees of freedom must be positive")
        self.nu = float(nu)

    def pdf(self, x):
        nu = self.nu
        x = np.asarray(x, dtype=float)
        c = math.lgamma((nu + 1) / 2) - math.lgamma(nu / 2) - 0.5 * math.log(nu * math.pi)
        return _out(np.exp(c - (nu + 1) / 2 * np.log1p(x * x / nu)))

    def _cdf(self, x):
        x = np.asarray(x, dtype=float)
        nu = self.nu
        t = nu / (nu + x * x)
        ib = np.vectorize(lambda v: _betainc(nu / 2, 0.5, v), otypes=[float])(t)
        return np.where(x >= 0, 1 - 0.5 * ib, 0.5 * ib)

    def random(self, n: int | None = 1, *, seed: int | None = None):
        g = generator(seed)
        return float(g.standard_t(self.nu)) if n is None else g.standard_t(self.nu, int(n))

    @property
    def mean(self):
        return 0.0 if self.nu > 1 else math.nan

    @property
    def var(self):
        if self.nu > 2:
            return self.nu / (self.nu - 2)
        return math.inf if self.nu > 1 else math.nan

    def _support_hint(self):
        return -50.0, 50.0

    def plot_domain(self):
        return -8.0, 8.0

    def __repr__(self):
        return f"tdist({fmt_num(self.nu)})"


class Binomial(Distribution):
    discrete = True

    def __init__(self, n: int, p: float = 0.5):
        if not 0 <= p <= 1:
            raise ValueError("binomialdist: p must be between 0 and 1")
        self.n, self.p = int(n), float(p)

    def pdf(self, k):
        k = np.asarray(k, dtype=float)
        n, p = self.n, self.p
        valid = (k == np.floor(k)) & (k >= 0) & (k <= n)
        kk = np.where(valid, k, 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            logc = _lgamma(n + 1) - _lgamma(kk + 1) - _lgamma(n - kk + 1)
            logp = kk * _safe_log(p) + (n - kk) * _safe_log(1 - p)
        return _out(np.where(valid, np.exp(logc + logp), 0.0))

    def _cdf(self, x):
        x = np.asarray(x, dtype=float)
        ks = np.arange(self.n + 1)
        pm = np.asarray(self.pdf(ks), dtype=float)
        cum = np.cumsum(pm)
        idx = np.clip(np.floor(x).astype(int), -1, self.n)
        return np.where(idx < 0, 0.0, cum[np.clip(idx, 0, self.n)])

    def random(self, n: int | None = 1, *, seed: int | None = None):
        g = generator(seed)
        return int(g.binomial(self.n, self.p)) if n is None else g.binomial(self.n, self.p, int(n))

    @property
    def mean(self):
        return self.n * self.p

    @property
    def var(self):
        return self.n * self.p * (1 - self.p)

    def _support_hint(self):
        return 0.0, float(self.n)

    def plot_domain(self):
        return 0.0, float(self.n)

    def __repr__(self):
        return f"binomialdist({self.n}, {fmt_num(self.p)})"


class Poisson(Distribution):
    discrete = True

    def __init__(self, lam: float):
        if lam <= 0:
            raise ValueError("poissondist: mean must be positive")
        self.lam = float(lam)

    def pdf(self, k):
        k = np.asarray(k, dtype=float)
        valid = (k == np.floor(k)) & (k >= 0)
        kk = np.where(valid, k, 0)
        return _out(np.where(valid, np.exp(kk * math.log(self.lam) - self.lam - _lgamma(kk + 1)), 0.0))

    def _cdf(self, x):
        x = np.asarray(x, dtype=float)
        top = int(max(np.max(np.floor(x)) if x.size else 0, 0))
        ks = np.arange(top + 1)
        cum = np.cumsum(np.asarray(self.pdf(ks), dtype=float))
        idx = np.floor(x).astype(int)
        return np.where(idx < 0, 0.0, cum[np.clip(idx, 0, top)])

    def random(self, n: int | None = 1, *, seed: int | None = None):
        g = generator(seed)
        return int(g.poisson(self.lam)) if n is None else g.poisson(self.lam, int(n))

    @property
    def mean(self):
        return self.lam

    @property
    def var(self):
        return self.lam

    def _support_hint(self):
        return 0.0, self.lam + 10 * math.sqrt(self.lam) + 10

    def plot_domain(self):
        return 0.0, math.ceil(self.lam + 5 * math.sqrt(self.lam) + 3)

    def __repr__(self):
        return f"poissondist({fmt_num(self.lam)})"


class Uniform(Distribution):
    def __init__(self, a: float = 0.0, b: float = 1.0):
        if b <= a:
            raise ValueError("uniformdist: need a < b")
        self.a, self.b = float(a), float(b)

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        return _out(np.where((x >= self.a) & (x <= self.b), 1 / (self.b - self.a), 0.0))

    def _cdf(self, x):
        return np.clip((np.asarray(x, dtype=float) - self.a) / (self.b - self.a), 0, 1)

    def random(self, n: int | None = 1, *, seed: int | None = None):
        g = generator(seed)
        return float(g.uniform(self.a, self.b)) if n is None else g.uniform(self.a, self.b, int(n))

    @property
    def mean(self):
        return (self.a + self.b) / 2

    @property
    def var(self):
        return (self.b - self.a) ** 2 / 12

    def _support_hint(self):
        return self.a, self.b

    def plot_domain(self):
        w = self.b - self.a
        return self.a - 0.25 * w, self.b + 0.25 * w

    def __repr__(self):
        return f"uniformdist({fmt_num(self.a)}, {fmt_num(self.b)})"


def normaldist(mu: float = 0.0, sigma: float = 1.0) -> Normal:
    """Normal distribution with mean ``mu`` and standard deviation ``sigma``."""
    return Normal(mu, sigma)


def tdist(nu: float) -> StudentT:
    """Student's t-distribution with ``nu`` degrees of freedom."""
    return StudentT(nu)


def binomialdist(n: int, p: float = 0.5) -> Binomial:
    """Number of successes in ``n`` trials with success probability ``p``."""
    return Binomial(n, p)


def poissondist(lam: float) -> Poisson:
    """Poisson distribution with mean ``lam``."""
    return Poisson(lam)


def uniformdist(a: float = 0.0, b: float = 1.0) -> Uniform:
    """Continuous uniform distribution on ``[a, b]``."""
    return Uniform(a, b)


# --------------------------------------------------------------------------------------------
# special functions


def _safe_log(v: float) -> float:
    return math.log(v) if v > 0 else -math.inf


def _betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b) via Lentz's continued fraction."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def _betacf(a: float, b: float, x: float) -> float:
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return h
