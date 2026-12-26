"""Ink: strokes drawn on the graph with the pen, and the pictures a network reads from them.

``ink = threo.ink()`` turns on the pen: drawing on the graph adds strokes to ``ink``, and the
cells that read it re-run after each stroke. ``ink.letters()`` splits the strokes into letters,
left to right, and ``letter.image()`` draws one as a 28×28 picture, the input that
``threo.model("letters")`` reads.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from ._runtime import RT
from .observable import Observable

__all__ = ["Ink", "ink", "raster", "split"]


def _as_stroke(points: Any) -> np.ndarray:
    arr = np.asarray(points, dtype=float).reshape(-1, 2)
    return arr[np.all(np.isfinite(arr), axis=1)]


def _resample(p: np.ndarray, step: float) -> np.ndarray:
    """Points every ``step`` along the polyline ``p``, so a stroke's ink doesn't depend on how fast
    it was drawn."""
    if len(p) < 2:
        return p
    d = np.hypot(*np.diff(p, axis=0).T)
    s = np.concatenate([[0.0], np.cumsum(d)])
    if s[-1] <= 0:
        return p[:1]
    t = np.arange(0.0, s[-1] + 1e-9, step)
    return np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])])


def raster(strokes: Any, size: int = 28) -> np.ndarray:
    """Draw strokes as a ``size``×``size`` grayscale picture (values 0 to 1, row 0 at the top).

    The strokes are scaled to fit a box 5/7 of the picture across, keeping their shape, and
    centred, so a letter looks the same however big it was written and wherever it was.
    """
    strokes = [s for s in (_as_stroke(s) for s in strokes) if len(s)]
    img = np.zeros(size * size)
    if not strokes:
        return img.reshape(size, size)
    pts = np.vstack(strokes)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = float(max(hi[0] - lo[0], hi[1] - lo[1]))
    scale = (size * 5 / 7) / span if span > 0 else 1.0
    centre = (lo + hi) / 2
    for s in strokes:
        p = _resample((s - centre) * scale, 0.35)
        x = p[:, 0] + size / 2 - 0.5
        y = size / 2 - 0.5 - p[:, 1]
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - x0, y - y0
        for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            xi, yi = x0 + dx, y0 + dy
            ok = (xi >= 0) & (xi < size) & (yi >= 0) & (yi < size)
            img += np.bincount(yi[ok] * size + xi[ok], weights=w[ok], minlength=size * size)
    img = img.reshape(size, size)
    for axis in (0, 1):  # a soft pen: blur by [1/4, 1/2, 1/4] along each axis
        b = img * 0.5
        if axis == 0:
            b[1:] += img[:-1] * 0.25
            b[:-1] += img[1:] * 0.25
        else:
            b[:, 1:] += img[:, :-1] * 0.25
            b[:, :-1] += img[:, 1:] * 0.25
        img = b
    return np.clip(img * 1.6, 0.0, 1.0)


def split(strokes: Any) -> list[list[int]]:
    """Group strokes into letters: a stroke joins the letter it overlaps most from side to side
    (at least half of the narrower one), so the dot of an i and the bar of a t join their letter.
    A stroke that spans two letters, like the bar of an H drawn after both sides, joins them.
    Returns the strokes' indices for each letter, left to right."""
    strokes = [_as_stroke(s) for s in strokes]
    groups: list[dict[str, Any]] = []
    for i, s in enumerate(strokes):
        if not len(s):
            continue
        lo, hi = float(s[:, 0].min()), float(s[:, 0].max())
        ylo, yhi = float(s[:, 1].min()), float(s[:, 1].max())
        hits: list[tuple[float, bool, dict[str, Any]]] = []  # (score, covers it, group)
        for g in groups:
            tol = 0.1 * max(yhi - ylo, g["yhi"] - g["ylo"], hi - lo, g["hi"] - g["lo"])
            overlap = min(hi, g["hi"]) - max(lo, g["lo"]) + tol
            narrow = min(hi - lo, g["hi"] - g["lo"])
            if overlap > 0 and overlap >= 0.5 * narrow:
                covers = overlap >= 0.5 * (g["hi"] - g["lo"])
                hits.append((overlap / max(narrow, 1e-9), covers, g))
        if not hits:
            groups.append({"lo": lo, "hi": hi, "ylo": ylo, "yhi": yhi, "members": [i]})
            continue
        # every letter this stroke covers most of becomes one; otherwise it joins the best
        joined = [g for _, covers, g in hits if covers]
        if len(joined) < 2:
            joined = [max(hits, key=lambda h: h[0])[2]]
        first = joined[0]
        for g in joined[1:]:
            first["members"] += g["members"]
            first["lo"], first["hi"] = min(first["lo"], g["lo"]), max(first["hi"], g["hi"])
            first["ylo"], first["yhi"] = min(first["ylo"], g["ylo"]), max(first["yhi"], g["yhi"])
            groups.remove(g)
        first["members"] = sorted(first["members"] + [i])
        first["lo"], first["hi"] = min(first["lo"], lo), max(first["hi"], hi)
        first["ylo"], first["yhi"] = min(first["ylo"], ylo), max(first["yhi"], yhi)
    groups.sort(key=lambda g: (g["lo"] + g["hi"]) / 2)
    return [g["members"] for g in groups]


class Ink(Observable):
    """Strokes drawn with the pen: ``ink[i]`` is stroke i as points, ``len(ink)`` how many there
    are. ``letters()`` splits them into letters and ``image()`` draws them as a picture."""

    def __init__(self, strokes: Any = None):
        self._strokes: list[np.ndarray] = [s for s in (_as_stroke(s) for s in strokes or []) if len(s)]

    def _changed(self) -> None:
        super()._changed()
        if RT.kernel is not None:
            RT.kernel.ink_changed(self)

    # -- strokes --------------------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self._strokes)

    def __iter__(self) -> Iterator[Any]:
        return (self[i] for i in range(len(self)))

    def __getitem__(self, i: int):
        from .geometry import PointArray

        return PointArray(self._strokes[i].copy())

    @property
    def strokes(self) -> list[np.ndarray]:
        """Each stroke as an n×2 array of (x, y) points, in the order they were drawn."""
        return [s.copy() for s in self._strokes]

    def add(self, points: Any) -> None:
        """Add a stroke (a list of points), as drawing one does."""
        s = _as_stroke(points)
        if len(s):
            self._strokes.append(s)
            self._changed()

    def undo(self) -> None:
        """Remove the last stroke."""
        if self._strokes:
            self._strokes.pop()
            self._changed()

    def clear(self) -> None:
        """Remove every stroke."""
        if self._strokes:
            self._strokes = []
            self._changed()

    # -- shape ----------------------------------------------------------------------------------
    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """``(xmin, xmax, ymin, ymax)`` around every stroke (all zero when there are none)."""
        if not self._strokes:
            return (0.0, 0.0, 0.0, 0.0)
        p = np.vstack(self._strokes)
        return (float(p[:, 0].min()), float(p[:, 0].max()), float(p[:, 1].min()), float(p[:, 1].max()))

    @property
    def width(self) -> float:
        b = self.bounds
        return b[1] - b[0]

    @property
    def height(self) -> float:
        b = self.bounds
        return b[3] - b[2]

    def letters(self) -> list[Ink]:
        """The strokes grouped into letters, left to right (see ``threo.ink``)."""
        return [Ink([self._strokes[i] for i in grp]) for grp in split(self._strokes)]

    def image(self, size: int = 28) -> np.ndarray:
        """The strokes drawn as a ``size``×``size`` picture, 0 (paper) to 1 (ink), row 0 at the top."""
        return raster(self._strokes, size)

    def __repr__(self) -> str:
        n = len(self._strokes)
        return f"ink({n} stroke{'s' if n != 1 else ''})"


def ink(strokes: Any = None, *, color: str = "black", width: float = 3) -> Ink:
    """A place to write: drawing on the graph adds strokes to it, and the cells that read it re-run
    after each stroke.

    While a graph has ink, the ✎ button in its corner switches the pointer between drawing and
    moving the graph (two fingers always move and zoom). Clear it with ``ink.clear()``, for
    example from ``threo.button("clear", ink.clear)``, or take back a stroke with ``ink.undo()``.
    ``ink.letters()`` splits what was written into letters, for ``threo.model("letters")``.

    In 3odesic, what is written on it is kept with the graph: it is still there when the graph is
    opened again or shared, and when its cell runs again. ``strokes`` are what it starts with
    until something is written on it.
    """
    from .plotting import plot

    obj = Ink(strokes)
    if RT.kernel is not None:
        RT.kernel.adopt_ink(obj)
    plot(obj, color=color, width=width)
    return obj
