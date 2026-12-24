"""Sampling polar plots for the current viewport: curves ``r = f(θ)``, equations in r and θ
(``r**2 == cos(2*θ)``) and regions (``r < 1 + cos(θ)``).

A point has many polar coordinates: (r, θ), (r, θ + 2π), (−r, θ + π)… Like a textbook, a point
is on a polar graph when any of them satisfies it, within the θ range of the plot (one turn,
0 to 2π, unless another is given), so ``r == θ`` over three turns is a spiral with three turns.
Regions use r ≥ 0 only, so ``r < 1 + cos(θ)`` is the inside of the cardioid.

Only the angles that can reach the viewport are sampled, at a density set by the zoom, so a
curve stays smooth however far in you zoom.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Callable
from typing import Any

import numpy as np

from . import _sampling as S
from ._runtime import RT

TAU = 2 * math.pi
MAX_TURNS = 64
CURVE_PX = 1.5  # target spacing of curve samples, in screen pixels
CURVE_BUDGET = 40_000
GRID_PX_R, GRID_PX_THETA = 5.0, 7.0  # contour cell size along r and θ, in screen pixels
GRID_BUDGET = 120_000
REFINE_STEPS = 14


def check_range(theta: tuple[float, float]) -> tuple[float, float]:
    t0, t1 = float(theta[0]), float(theta[1])
    if not (math.isfinite(t0) and math.isfinite(t1)) or t1 <= t0:
        raise ValueError("theta range must be (start, end) with start < end")
    if t1 - t0 > MAX_TURNS * TAU:
        raise ValueError(f"theta range is more than {MAX_TURNS} turns")
    return t0, t1


# --------------------------------------------------------------------------------------------
# What part of the plane to sample


def _bounds() -> tuple[float, float, float, float, float]:
    """(xmin, xmax, ymin, ymax, pixels per unit): the viewport with a margin, or a wide area
    when drawing for a static page (which can't ask Python for more)."""
    vp = RT.viewport
    w, _ = RT.pixels
    scale = max(w, 1) / max(vp.xmax - vp.xmin, 1e-300)
    sx, sy = vp.xmax - vp.xmin, vp.ymax - vp.ymin
    k = 1.5 if RT.static else 0.1
    return vp.xmin - k * sx, vp.xmax + k * sx, vp.ymin - k * sy, vp.ymax + k * sy, scale


def _radii(b) -> tuple[float, float]:
    """Smallest and largest distance from the origin to the area."""
    xmin, xmax, ymin, ymax = b[:4]
    dx = max(xmin, 0.0, -xmax)
    dy = max(ymin, 0.0, -ymax)
    far = max(math.hypot(x, y) for x in (xmin, xmax) for y in (ymin, ymax))
    return math.hypot(dx, dy), far


def _angles(b) -> tuple[float, float] | None:
    """The directions (lo, hi) from the origin that cross the area, or None for all of them
    (the origin is inside)."""
    xmin, xmax, ymin, ymax = b[:4]
    if xmin <= 0 <= xmax and ymin <= 0 <= ymax:
        return None
    mid = math.atan2((ymin + ymax) / 2, (xmin + xmax) / 2)
    rel = [math.remainder(math.atan2(y, x) - mid, TAU) for x in (xmin, xmax) for y in (ymin, ymax)]
    return mid + min(rel), mid + max(rel)


def _windows(t0: float, t1: float, angles: tuple[float, float] | None, shift: float) -> list[tuple[float, float]]:
    """The parts of [t0, t1] where a point at direction θ + shift can be in the area."""
    if angles is None:
        return [(t0, t1)]
    lo, hi = angles[0] - shift, angles[1] - shift
    out = []
    for k in range(math.floor((t0 - hi) / TAU), math.ceil((t1 - lo) / TAU) + 1):
        a, c = max(t0, lo + k * TAU), min(t1, hi + k * TAU)
        if c > a:
            out.append((a, c))
    return out


def _merge(ws: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, c in sorted(ws):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], c)
        else:
            out.append([a, c])
    return [(a, c) for a, c in out]


# --------------------------------------------------------------------------------------------
# Curves r = f(θ)


def _position(f: Callable, errs: S.SampleErrors | None) -> Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]:
    def pos(ts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        r = S.eval_vectorized(f, ts, errs)
        return r * np.cos(ts), r * np.sin(ts)

    return pos


def sample_curve(f: Callable, theta: tuple[float, float], samples: int | None,
                 errs: S.SampleErrors | None = None) -> tuple[np.ndarray, np.ndarray]:
    """xs, ys of the curve r = f(θ), with breaks (NaN) where it jumps."""
    t0, t1 = check_range(theta)
    b = _bounds()
    scale = b[4]
    if samples is not None or RT.static:
        n = int(samples) if samples is not None else int(min(60_000, max(2000, 4000 * (t1 - t0) / TAU)))
        windows, counts = [(t0, t1)], [max(n, 2)]
    else:
        _, far = _radii(b)
        angles = _angles(b)
        windows = _merge(_windows(t0, t1, angles, 0.0) + _windows(t0, t1, angles, math.pi))
        counts = [max(16, math.ceil((c - a) * far * scale / CURVE_PX)) for a, c in windows]
        total = sum(counts)
        if total > CURVE_BUDGET:
            counts = [max(16, int(n * CURVE_BUDGET / total)) for n in counts]
    pos = _position(f, errs)
    xs_all, ys_all = [], []
    for (a, c), n in zip(windows, counts):
        ts = np.linspace(a, c, n)
        xs, ys = pos(ts)
        xs, ys = insert_breaks(pos, ts, xs, ys, 1.0 / scale)
        if xs_all:
            xs_all.append(np.array([np.nan]))
            ys_all.append(np.array([np.nan]))
        xs_all.append(xs)
        ys_all.append(ys)
    if not xs_all:
        return np.zeros(0), np.zeros(0)
    return np.concatenate(xs_all), np.concatenate(ys_all)


def insert_breaks(pos: Callable, ts: np.ndarray, xs: np.ndarray, ys: np.ndarray, pixel: float,
                  max_candidates: int = 400) -> tuple[np.ndarray, np.ndarray]:
    """Break a parametric curve where it jumps (r = 1/cos θ at θ = π/2), found by bisecting the
    long steps: a jump stays wide however close the samples get, a steep stretch closes up."""
    if len(ts) < 2:
        return xs, ys
    with np.errstate(invalid="ignore"):
        gap = np.hypot(np.diff(xs), np.diff(ys))
        cand = np.nonzero(np.isfinite(gap) & (gap > 12 * pixel))[0]
    if len(cand) == 0:
        return xs, ys
    if len(cand) > max_candidates:
        cand = cand[np.argsort(-gap[cand])[:max_candidates]]
    a, c = ts[cand].copy(), ts[cand + 1].copy()
    ax, ay, cx, cy = xs[cand].copy(), ys[cand].copy(), xs[cand + 1].copy(), ys[cand + 1].copy()
    smooth = np.zeros(len(cand), dtype=bool)
    live = np.ones(len(cand), dtype=bool)
    for _ in range(48):
        idx = np.nonzero(live)[0]
        if len(idx) == 0:
            break
        m = (a[idx] + c[idx]) / 2
        mx, my = pos(m)
        bad = ~(np.isfinite(mx) & np.isfinite(my))
        left = np.hypot(mx - ax[idx], my - ay[idx]) >= np.hypot(cx[idx] - mx, cy[idx] - my)
        # keep the half with the wider step
        c[idx] = np.where(left, m, c[idx])
        cx[idx] = np.where(left, mx, cx[idx])
        cy[idx] = np.where(left, my, cy[idx])
        a[idx] = np.where(left, a[idx], m)
        ax[idx] = np.where(left, ax[idx], mx)
        ay[idx] = np.where(left, ay[idx], my)
        closed = np.hypot(cx[idx] - ax[idx], cy[idx] - ay[idx]) < 2 * pixel
        smooth[idx[closed & ~bad]] = True
        stuck = (c[idx] - a[idx]) <= 1e-12 * np.maximum(1.0, np.abs(a[idx]))
        live[idx[closed | bad | stuck]] = False
    jumps = np.sort(cand[~smooth]) + 1
    if len(jumps) == 0:
        return xs, ys
    return np.insert(xs, jumps, np.nan), np.insert(ys, jumps, np.nan)


# --------------------------------------------------------------------------------------------
# Equations F(r, θ) = 0: marching squares in (r, θ), then mapped to the plane


def _bands(rmin: float, rmax: float, scale: float) -> list[tuple[float, float]]:
    """Rings from rmax inwards, each half the radius of the last, so the angular step can grow
    towards the origin while staying a few pixels long."""
    out, hi = [], rmax
    while hi > rmin:
        lo = hi / 2
        if lo <= rmin or lo * scale < 24:
            lo = rmin
        out.append((lo, hi))
        hi = lo
    return out


def contour(F: Callable, theta: tuple[float, float],
            errs: S.SampleErrors | None = None) -> tuple[np.ndarray, np.ndarray]:
    """xs, ys of the segments (separated by NaN) where F(r, θ) = 0, F given as a field
    (``lhs - rhs`` for an equation)."""
    t0, t1 = check_range(theta)
    b = _bounds()
    scale = b[4]
    rmin, rmax = _radii(b)
    angles = _angles(b)
    grids = []  # (r lo, r hi, θ lo, θ hi, sign)
    for sign, shift in ((1.0, 0.0), (-1.0, math.pi)):
        for wa, wc in _windows(t0, t1, angles, shift):
            for lo, hi in _bands(rmin, rmax, scale):
                grids.append((lo, hi, wa, wc, sign))
    sizes = [((hi - lo) * scale / GRID_PX_R, (wc - wa) * hi * scale / GRID_PX_THETA) for lo, hi, wa, wc, _ in grids]
    total = sum(max(nr, 2) * max(nt, 3) for nr, nt in sizes)
    k = math.sqrt(total / GRID_BUDGET) if total > GRID_BUDGET else 1.0
    cells = []
    for (lo, hi, wa, wc, sign), (nr, nt) in zip(grids, sizes):
        rs = sign * _axis(lo, hi, max(2, min(600, math.ceil(nr / k) + 1)))
        ts = _axis(wa, wc, max(3, min(6000, math.ceil(nt / k) + 1)))
        c = _cells(F, rs, ts, errs)
        if c is not None:
            cells.append(c)
    if not cells:
        return np.zeros(0), np.zeros(0)
    v, r, t = (np.concatenate([c[q] for c in cells], axis=1) for q in range(3))
    seg = _segments(F, v, r, t, errs)  # rows: r1, θ1, r2, θ2
    n = len(seg)
    xs = np.full(3 * n, np.nan)
    ys = np.full(3 * n, np.nan)
    xs[0::3], ys[0::3] = seg[:, 0] * np.cos(seg[:, 1]), seg[:, 0] * np.sin(seg[:, 1])
    xs[1::3], ys[1::3] = seg[:, 2] * np.cos(seg[:, 3]), seg[:, 2] * np.sin(seg[:, 3])
    return xs, ys


def _axis(lo: float, hi: float, n: int) -> np.ndarray:
    """n samples from lo to hi, the inner ones nudged off round fractions of the range, so a
    pole at a "nice" angle (tan at π/2) is never sampled exactly."""
    a = np.linspace(lo, hi, n)
    if n > 2:
        a[1:-1] += 0.0173 * (hi - lo) / (n - 1)
    return a


def _cells(F: Callable, rs: np.ndarray, ts: np.ndarray, errs: S.SampleErrors | None):
    """The cells of the grid rs × ts whose corners change sign: their corner values and
    positions, each shaped (4, cells), corners counter-clockwise from (r_j, θ_i)."""
    R, T = np.meshgrid(rs, ts)  # rows: θ, columns: r
    V = S.eval_grid(F, R, T, errs)
    with np.errstate(invalid="ignore"):
        pos = V > 0
    fin = np.isfinite(V)
    p00, p10, p01, p11 = pos[:-1, :-1], pos[:-1, 1:], pos[1:, :-1], pos[1:, 1:]
    ok = fin[:-1, :-1] & fin[:-1, 1:] & fin[1:, :-1] & fin[1:, 1:]
    i, j = np.nonzero(ok & ~((p00 == p10) & (p10 == p11) & (p11 == p01)))
    if len(i) == 0:
        return None
    ii = np.stack([i, i, i + 1, i + 1])
    jj = np.stack([j, j + 1, j + 1, j])
    return V[ii, jj], R[ii, jj], T[ii, jj]


def _segments(F: Callable, v: np.ndarray, r: np.ndarray, t: np.ndarray, errs: S.SampleErrors | None) -> np.ndarray:
    """Marching squares on cells given by their corners (shaped (4, n)): segments (r1, θ1, r2, θ2)."""
    nxt = [1, 2, 3, 0]
    # edges B, R, T, L run from corner e to corner e + 1; every crossing is refined in one batch
    er, et = _crossings(F, v, v[nxt], r, r[nxt], t, t[nxt], errs)
    has = np.isfinite(er)
    count = has.sum(axis=0)
    out = []
    two = np.nonzero(count == 2)[0]
    if len(two):
        f = np.argmax(has[:, two], axis=0)
        s = 3 - np.argmax(has[::-1, two], axis=0)
        out.append(np.column_stack([er[f, two], et[f, two], er[s, two], et[s, two]]))
    four = np.nonzero(count == 4)[0]
    if len(four):
        v00, v10, v11, v01 = v[0, four], v[1, four], v[2, four], v[3, four]
        joined = ((v00 + v10 + v01 + v11) > 0) == (v00 > 0)  # v00 reaches v11 through the centre
        # joined: cut off the corners v10 (B–R) and v01 (T–L); otherwise v00 (L–B) and v11 (R–T)
        a1, b1 = np.where(joined, 0, 3), np.where(joined, 1, 0)
        a2, b2 = np.where(joined, 2, 1), np.where(joined, 3, 2)
        out.append(np.column_stack([er[a1, four], et[a1, four], er[b1, four], et[b1, four]]))
        out.append(np.column_stack([er[a2, four], et[a2, four], er[b2, four], et[b2, four]]))
    return np.concatenate(out) if out else np.zeros((0, 4))


def _crossings(F, va, vb, ra, rb, ta, tb, errs) -> tuple[np.ndarray, np.ndarray]:
    """Where F crosses 0 along each edge (NaN where it doesn't), refined by bisection. A sign
    change whose values grow as it is narrowed is a pole (1/cos θ at π/2), not a crossing."""
    with np.errstate(invalid="ignore"):
        cross = np.isfinite(va) & np.isfinite(vb) & ((va > 0) != (vb > 0))
    r_out = np.full(va.shape, np.nan)
    t_out = np.full(va.shape, np.nan)
    if not cross.any():
        return r_out, t_out
    a_r, a_t, b_r, b_t = ra[cross], ta[cross], rb[cross], tb[cross]
    fa, fb = va[cross], vb[cross]
    small, large = np.minimum(np.abs(fa), np.abs(fb)), np.maximum(np.abs(fa), np.abs(fb))
    undefined = np.zeros(len(fa), dtype=bool)
    for _ in range(REFINE_STEPS):
        m_r, m_t = (a_r + b_r) / 2, (a_t + b_t) / 2
        fm = S.eval_grid(F, m_r, m_t, errs)
        undefined |= ~np.isfinite(fm)
        fm = np.where(np.isfinite(fm), fm, fa)
        left = (fm > 0) != (fa > 0)  # the crossing is between a and m
        b_r, b_t, fb = np.where(left, m_r, b_r), np.where(left, m_t, b_t), np.where(left, fm, fb)
        a_r, a_t, fa = np.where(left, a_r, m_r), np.where(left, a_t, m_t), np.where(left, fa, fm)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        # near a root the values shrink with the bracket; near a pole they grow
        root = ~undefined & (np.minimum(np.abs(fa), np.abs(fb)) <= np.maximum(small, large / 256))
        w = np.where(fa == fb, 0.5, fa / (fa - fb))
    w = np.clip(np.nan_to_num(w, nan=0.5), 0.0, 1.0)
    r_out[cross] = np.where(root, a_r + (b_r - a_r) * w, np.nan)
    t_out[cross] = np.where(root, a_t + (b_t - a_t) * w, np.nan)
    return r_out, t_out


# --------------------------------------------------------------------------------------------
# Regions pred(r, θ)


def region_field(pred: Callable, theta: tuple[float, float],
                 errs: S.SampleErrors | None = None) -> Callable[[Any, Any], np.ndarray]:
    """``pred(r, θ)`` as a field over (x, y), positive inside, for the region renderer. A point
    is inside when one of its angles θ + 2πk in the θ range (with r ≥ 0) satisfies ``pred``; the
    field is the largest such margin, so the boundary is traced exactly."""
    t0, t1 = check_range(theta)
    ks = range(math.ceil((t0 - math.pi) / TAU), math.floor((t1 + math.pi) / TAU) + 1)

    def margins(rho: np.ndarray, th: np.ndarray) -> np.ndarray:
        try:
            return _margin(pred(S._coords(rho), S._coords(th)), rho.shape)
        except KeyboardInterrupt:
            raise
        except Exception:  # noqa: BLE001 - not vectorised: one point at a time
            out = np.empty(rho.size)
            for i, (a, b) in enumerate(zip(rho.ravel(), th.ravel())):
                try:
                    out[i] = float(_margin(pred(S._coords(a), S._coords(b)), ()))
                except KeyboardInterrupt:
                    raise
                except Exception as e:  # noqa: BLE001 - user code
                    if errs is not None:
                        errs.note(e)
                    out[i] = -np.inf
            return out.reshape(rho.shape)

    def field(x: Any, y: Any) -> np.ndarray:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        rho, phi = np.hypot(x, y), np.arctan2(y, x)
        best = np.full(rho.shape, -np.inf)
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for k in ks:
                th = phi + k * TAU
                # outside the θ range counts as outside, by the distance to the range's edge
                edge = np.minimum(rho * (th - t0), rho * (t1 - th)) + 1e-12
                best = np.fmax(best, np.minimum(margins(rho, th), edge))
        return np.nan_to_num(best, nan=-1.0, neginf=-1.0)

    return field


def _margin(out: Any, shape: tuple[int, ...]) -> np.ndarray:
    margin = getattr(out, "margin", None)
    if margin is not None:
        m = np.asarray(margin, dtype=float)
    else:
        arr = np.asarray(out)
        m = np.where(arr, 1.0, -1.0) if arr.dtype == bool else arr.astype(float)
    m = np.broadcast_to(m, shape)
    return np.where(np.isnan(m), -np.inf, m)
