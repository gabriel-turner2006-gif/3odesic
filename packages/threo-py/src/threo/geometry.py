"""Points, point arrays and shapes.

``Point`` and ``PointArray`` are *live*: mutate them (``P[3] = (0.5, 0.2)``, ``A.x += 1``,
``P.append(...)``) or drag them on the graph, and everything plotted from them redraws. Inside
3odesic the cells that depend on them re-run too.

The shapes (segment, line, ray, vector, polygon, circle) are values: they copy the coordinates
they were built from. They follow their inputs because the cell that builds them re-runs.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from typing import Any

import numpy as np

from ._util import fmt_num, is_number
from .observable import Observable

# --------------------------------------------------------------------------------------------
# Point


class Point(Observable):
    """A 2-D point. ``P[i]`` of a :class:`PointArray` is a live view into the array."""

    __array_priority__ = 20

    def __init__(self, x: float = 0.0, y: float = 0.0, *, _parent: PointArray | None = None, _index: int = 0):
        self._parent = _parent
        self._index = _index
        if _parent is None:
            self._x = float(x)
            self._y = float(y)

    # -- storage ---------------------------------------------------------------------------
    @property
    def x(self) -> float:
        if self._parent is not None:
            return float(self._parent._data[self._index, 0])
        return self._x

    @x.setter
    def x(self, v: float) -> None:
        self._set(float(v), self.y)

    @property
    def y(self) -> float:
        if self._parent is not None:
            return float(self._parent._data[self._index, 1])
        return self._y

    @y.setter
    def y(self, v: float) -> None:
        self._set(self.x, float(v))

    # -- polar coordinates -----------------------------------------------------------------
    @property
    def r(self) -> float:
        """Distance from the origin. Setting it keeps the angle."""
        return math.hypot(self.x, self.y)

    @r.setter
    def r(self, v: float) -> None:
        th = self.theta
        self._set(float(v) * math.cos(th), float(v) * math.sin(th))

    @property
    def theta(self) -> float:
        """Angle from the positive x-axis, in radians (−π to π). Setting it keeps the distance."""
        return math.atan2(self.y, self.x)

    @theta.setter
    def theta(self, v: float) -> None:
        r = self.r
        self._set(r * math.cos(float(v)), r * math.sin(float(v)))

    def _set(self, x: float, y: float) -> None:
        if self._parent is not None:
            self._parent._data[self._index] = (x, y)
            self._parent._changed()
        else:
            self._x, self._y = float(x), float(y)
            self._changed()

    @property
    def _version(self) -> int:  # type: ignore[override]
        if self._parent is not None:
            return self._parent._version
        return self.__dict__.get("_v", 0)

    @_version.setter
    def _version(self, v: int) -> None:
        self.__dict__["_v"] = v

    def set(self, x: float, y: float) -> Point:
        """Move the point to (x, y). Returns the point."""
        self._set(float(x), float(y))
        return self

    def copy(self) -> Point:
        return Point(self.x, self.y)

    # -- sequence protocol (so `x, y = p` works) ------------------------------------------
    def __iter__(self) -> Iterator[float]:
        yield self.x
        yield self.y

    def __len__(self) -> int:
        return 2

    def __getitem__(self, i: int) -> float:
        return (self.x, self.y)[i]

    def __array__(self, dtype=None, copy=None):
        return np.array([self.x, self.y], dtype=dtype or float)

    # -- arithmetic (Desmos point arithmetic) ---------------------------------------------
    def __add__(self, other: Any) -> Point:
        ox, oy = _xy(other)
        return Point(self.x + ox, self.y + oy)

    __radd__ = __add__

    def __sub__(self, other: Any) -> Point:
        ox, oy = _xy(other)
        return Point(self.x - ox, self.y - oy)

    def __rsub__(self, other: Any) -> Point:
        ox, oy = _xy(other)
        return Point(ox - self.x, oy - self.y)

    def __mul__(self, k: Any) -> Point:
        if not is_number(k):
            return NotImplemented
        return Point(self.x * k, self.y * k)

    __rmul__ = __mul__

    def __truediv__(self, k: Any) -> Point:
        if not is_number(k):
            return NotImplemented
        return Point(self.x / k, self.y / k)

    def __neg__(self) -> Point:
        return Point(-self.x, -self.y)

    def __abs__(self) -> float:
        return math.hypot(self.x, self.y)

    def __eq__(self, other: object) -> bool:
        try:
            ox, oy = _xy(other)
        except (TypeError, ValueError):
            return NotImplemented
        return self.x == ox and self.y == oy

    __hash__ = None  # type: ignore[assignment]  # mutable

    def __repr__(self) -> str:
        return f"({fmt_num(self.x, 6)}, {fmt_num(self.y, 6)})"


def point(x: Any, y: float | None = None) -> Point:
    """A point: ``point(1, 2)`` or ``point((1, 2))``."""
    if y is None:
        px, py = _xy(x)
        return Point(px, py)
    return Point(float(x), float(y))


def polarpoint(r: Any, theta: Any) -> Point | PointArray:
    """The point at distance ``r`` from the origin and angle ``theta`` (radians, counter-clockwise
    from the positive x-axis). Lists of ``r`` and ``theta`` give a list of points.

    ``plot(P, drag="theta")`` lets the point be dragged around its circle, and ``drag="r"`` along
    its ray. ``P.r`` and ``P.theta`` read its polar coordinates back."""
    rr, tt = np.asarray(r, dtype=float), np.asarray(theta, dtype=float)
    if rr.ndim == 0 and tt.ndim == 0:
        return Point(float(rr) * math.cos(float(tt)), float(rr) * math.sin(float(tt)))
    rr, tt = np.broadcast_arrays(rr, tt)
    rr, tt = rr.ravel(), tt.ravel()
    return PointArray(np.column_stack([rr * np.cos(tt), rr * np.sin(tt)]))


# --------------------------------------------------------------------------------------------
# PointArray


class PointArray(Observable):
    """A mutable list of points, stored as an N×2 numpy array.

    * ``P[i]`` is a live :class:`Point` view; ``P[i] = (x, y)`` moves a point.
    * ``P.x`` / ``P.y`` are read-only arrays of coordinates; assign ``P.x = ...`` to replace them.
    * ``P + (1, 0)`` translates, ``2 * P`` scales (both return new arrays).
    """

    __array_priority__ = 20

    def __init__(self, data: Any = None):
        if data is None:
            data = np.zeros((0, 2))
        arr = np.array(data, dtype=float)
        if arr.ndim == 1 and arr.size == 0:
            arr = arr.reshape(0, 2)
        if arr.ndim != 2 or arr.shape[1] != 2:
            raise ValueError(f"PointArray needs N×2 data, got shape {arr.shape}")
        self._data = arr

    @classmethod
    def from_points(cls, points: Iterable[Any]) -> PointArray:
        rows = [_xy(p) for p in points]
        return cls(np.array(rows, dtype=float).reshape(-1, 2))

    # -- sequence protocol ---------------------------------------------------------------
    def __len__(self) -> int:
        return self._data.shape[0]

    def __iter__(self) -> Iterator[Point]:
        for i in range(len(self)):
            yield Point(_parent=self, _index=i)

    def __getitem__(self, idx: Any):
        if isinstance(idx, (int, np.integer)):
            i = int(idx)
            if i < 0:
                i += len(self)
            if not 0 <= i < len(self):
                raise IndexError(f"point index {idx} out of range for {len(self)} points")
            return Point(_parent=self, _index=i)
        return PointArray(self._data[_index_array(idx)])

    def __setitem__(self, idx: Any, value: Any) -> None:
        if isinstance(idx, (int, np.integer)):
            self._data[int(idx)] = _xy(value)
        else:
            val = np.asarray(value._data if isinstance(value, PointArray) else value, dtype=float)
            self._data[_index_array(idx)] = val
        self._changed()

    def __delitem__(self, idx: Any) -> None:
        self._data = np.delete(self._data, idx, axis=0)
        self._changed()

    def __array__(self, dtype=None, copy=None):
        return np.array(self._data, dtype=dtype or float)

    def __contains__(self, p: Any) -> bool:
        x, y = _xy(p)
        return bool(np.any((self._data[:, 0] == x) & (self._data[:, 1] == y)))

    # -- coordinates -----------------------------------------------------------------------
    @property
    def x(self) -> np.ndarray:
        v = self._data[:, 0]
        v.flags.writeable = False
        return v

    @x.setter
    def x(self, values: Any) -> None:
        self._data[:, 0] = np.broadcast_to(np.asarray(values, dtype=float), (len(self),))
        self._changed()

    @property
    def y(self) -> np.ndarray:
        v = self._data[:, 1]
        v.flags.writeable = False
        return v

    @y.setter
    def y(self, values: Any) -> None:
        self._data[:, 1] = np.broadcast_to(np.asarray(values, dtype=float), (len(self),))
        self._changed()

    @property
    def r(self) -> np.ndarray:
        """Each point's distance from the origin. Assigning keeps the angles."""
        return np.hypot(self._data[:, 0], self._data[:, 1])

    @r.setter
    def r(self, values: Any) -> None:
        r = np.broadcast_to(np.asarray(values, dtype=float), (len(self),))
        th = self.theta
        self._data = np.column_stack([r * np.cos(th), r * np.sin(th)])
        self._changed()

    @property
    def theta(self) -> np.ndarray:
        """Each point's angle from the positive x-axis, in radians (−π to π). Assigning keeps
        the distances."""
        return np.arctan2(self._data[:, 1], self._data[:, 0])

    @theta.setter
    def theta(self, values: Any) -> None:
        th = np.broadcast_to(np.asarray(values, dtype=float), (len(self),))
        r = self.r
        self._data = np.column_stack([r * np.cos(th), r * np.sin(th)])
        self._changed()

    # -- mutation --------------------------------------------------------------------------
    def append(self, p: Any) -> None:
        self._data = np.vstack([self._data, np.asarray(_xy(p), dtype=float).reshape(1, 2)])
        self._changed()

    def extend(self, points: Iterable[Any]) -> None:
        extra = points._data if isinstance(points, PointArray) else [_xy(p) for p in points]
        extra = np.asarray(extra, dtype=float).reshape(-1, 2)
        self._data = np.vstack([self._data, extra])
        self._changed()

    def insert(self, i: int, p: Any) -> None:
        self._data = np.insert(self._data, i, _xy(p), axis=0)
        self._changed()

    def pop(self, i: int = -1) -> Point:
        if len(self) == 0:
            raise IndexError("pop from an empty PointArray")
        row = self._data[i].copy()
        self._data = np.delete(self._data, i, axis=0)
        self._changed()
        return Point(float(row[0]), float(row[1]))

    def clear(self) -> None:
        self._data = np.zeros((0, 2))
        self._changed()

    def set(self, data: Any) -> PointArray:
        """Replace every point at once (one redraw instead of N)."""
        new = PointArray(data._data if isinstance(data, PointArray) else data)
        self._data = new._data
        self._changed()
        return self

    def copy(self) -> PointArray:
        return PointArray(self._data.copy())

    def tolist(self) -> list[tuple[float, float]]:
        return [(float(a), float(b)) for a, b in self._data]

    # -- arithmetic --------------------------------------------------------------------------
    def __add__(self, other: Any) -> PointArray:
        return PointArray(self._data + _offset(other, len(self)))

    __radd__ = __add__

    def __sub__(self, other: Any) -> PointArray:
        return PointArray(self._data - _offset(other, len(self)))

    def __mul__(self, k: Any) -> PointArray:
        if not is_number(k):
            return NotImplemented
        return PointArray(self._data * k)

    __rmul__ = __mul__

    def __truediv__(self, k: Any) -> PointArray:
        if not is_number(k):
            return NotImplemented
        return PointArray(self._data / k)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PointArray):
            return self._data.shape == other._data.shape and bool(np.all(self._data == other._data))
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        n = len(self)
        head = ", ".join(repr(Point(a, b)) for a, b in self._data[:3])
        more = ", …" if n > 3 else ""
        return f"PointArray([{head}{more}], {n} points)"


def pointarray(x: Any = None, y: Any = None) -> PointArray:
    """A live list of points.

    ``pointarray(X, Y)`` pairs two lists of coordinates; ``pointarray([(1, 2), (3, 4)])`` takes
    pairs; an N×2 array or another PointArray works too. Scalars broadcast:
    ``pointarray(X, 0)`` puts every point on the x-axis.
    """
    if x is None:
        return PointArray()
    if y is None:
        if isinstance(x, PointArray):
            return x.copy()
        arr = np.asarray(x, dtype=object) if isinstance(x, list) else None
        if arr is not None and len(x) and isinstance(x[0], Point):
            return PointArray.from_points(x)
        return PointArray(np.asarray([_xy(p) for p in x], dtype=float).reshape(-1, 2))
    xs = np.asarray(x._threo_value() if hasattr(x, "_threo_value") else x, dtype=float)
    ys = np.asarray(y._threo_value() if hasattr(y, "_threo_value") else y, dtype=float)
    xs, ys = np.broadcast_arrays(np.atleast_1d(xs), np.atleast_1d(ys))
    return PointArray(np.column_stack([xs.ravel(), ys.ravel()]))


# --------------------------------------------------------------------------------------------
# Shapes (immutable values)


class _Shape:
    def _pts(self) -> np.ndarray:  # N×2 defining points
        raise NotImplementedError

    def _with(self, pts: np.ndarray, scale: float = 1.0):
        raise NotImplementedError


class Segment(_Shape):
    """A line segment between two points ``a`` and ``b``."""

    def __init__(self, a: Any, b: Any):
        self.a, self.b = Point(*_xy(a)), Point(*_xy(b))

    @property
    def length(self) -> float:
        return math.hypot(self.b.x - self.a.x, self.b.y - self.a.y)

    @property
    def midpoint(self) -> Point:
        return Point((self.a.x + self.b.x) / 2, (self.a.y + self.b.y) / 2)

    def _pts(self):
        return np.array([[self.a.x, self.a.y], [self.b.x, self.b.y]])

    def _with(self, pts, scale=1.0):
        return type(self)(pts[0], pts[1])

    def __repr__(self) -> str:
        return f"{type(self).__name__.lower()}({self.a!r}, {self.b!r})"


class Line(Segment):
    """The infinite line through two points."""

    @property
    def slope(self) -> float:
        dx = self.b.x - self.a.x
        return math.inf if dx == 0 else (self.b.y - self.a.y) / dx


class Ray(Segment):
    """A ray starting at ``a`` and passing through ``b``."""


class Vector(Segment):
    """An arrow from ``a`` to ``b``."""

    @property
    def dx(self) -> float:
        return self.b.x - self.a.x

    @property
    def dy(self) -> float:
        return self.b.y - self.a.y

    def __repr__(self) -> str:
        return f"vector({self.a!r} → {self.b!r})"


class Polygon(_Shape):
    """A closed shape through a list of vertices."""

    def __init__(self, points: Any):
        self.vertices = pointarray(points) if not isinstance(points, PointArray) else points.copy()

    @property
    def area(self) -> float:
        x, y = self.vertices.x, self.vertices.y
        return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)

    @property
    def perimeter(self) -> float:
        d = self.vertices._data
        return float(np.sum(np.hypot(*(np.roll(d, -1, axis=0) - d).T)))

    @property
    def centroid(self) -> Point:
        m = self.vertices._data.mean(axis=0)
        return Point(float(m[0]), float(m[1]))

    def _pts(self):
        return self.vertices._data

    def _with(self, pts, scale=1.0):
        return Polygon(PointArray(pts))

    def __len__(self) -> int:
        return len(self.vertices)

    def __repr__(self) -> str:
        return f"polygon({len(self.vertices)} vertices)"


class Circle(_Shape):
    """A circle with a ``center`` and radius ``r``."""

    def __init__(self, center: Any, r: float):
        self.center = Point(*_xy(center))
        self.r = float(r)

    @property
    def area(self) -> float:
        return math.pi * self.r**2

    @property
    def circumference(self) -> float:
        return 2 * math.pi * self.r

    def contains(self, p: Any) -> bool:
        x, y = _xy(p)
        return math.hypot(x - self.center.x, y - self.center.y) <= self.r

    def _pts(self):
        return np.array([[self.center.x, self.center.y]])

    def _with(self, pts, scale=1.0):
        return Circle(pts[0], self.r * abs(scale))

    def __repr__(self) -> str:
        return f"circle({self.center!r}, r={fmt_num(self.r, 6)})"


def segment(a: Any, b: Any) -> Segment:
    """The line segment from ``a`` to ``b``."""
    return Segment(a, b)


def line(a: Any, b: Any) -> Line:
    """The infinite line through ``a`` and ``b``."""
    return Line(a, b)


def ray(a: Any, b: Any) -> Ray:
    """A ray starting at ``a`` and passing through ``b``."""
    return Ray(a, b)


def vector(a: Any, b: Any = None) -> Vector:
    """``vector(a, b)`` is the arrow from a to b; ``vector(b)`` starts at the origin."""
    if b is None:
        return Vector((0, 0), a)
    return Vector(a, b)


def polygon(*points: Any) -> Polygon:
    """``polygon(P)`` from a point list, ``polygon(X, Y)`` from coordinate lists, or
    ``polygon(a, b, c, ...)`` from separate points."""
    if len(points) == 1:
        return Polygon(points[0])
    if len(points) == 2 and not _is_pair(points[0]) and not isinstance(points[0], Point):
        return Polygon(pointarray(points[0], points[1]))
    return Polygon(PointArray.from_points(points))


def circle(center: Any, r: float) -> Circle:
    """The circle with this center and radius ``r``."""
    return Circle(center, r)


# --------------------------------------------------------------------------------------------
# Measurements and transformations


def distance(a: Any, b: Any):
    """Distance between points. Vectorised: ``distance(P[i], P)`` is the list of distances from
    ``P[i]`` to every point of ``P``."""
    A, B = _coords(a), _coords(b)
    D = A - B
    d = np.hypot(D[..., 0], D[..., 1])
    if A.ndim == 1 and B.ndim == 1:
        return float(d)
    return d


def nearest(a: Any, targets: Any):
    """Index of the closest point in ``targets``: an int for one point, an array for many.

    ``labels = threo.nearest(P, M)`` gives every point of ``P`` the index of its closest point in
    ``M`` (the assignment step of k-means)."""
    A, T = _coords(a), _coords(targets)
    if T.ndim == 1:
        T = T[None, :]
    if len(T) == 0:
        raise ValueError("nearest: no target points")
    if A.ndim == 1:
        D = T - A
        return int(np.argmin(np.hypot(D[:, 0], D[:, 1])))
    D = A[:, None, :] - T[None, :, :]
    return np.argmin(np.hypot(D[..., 0], D[..., 1]), axis=1)


def midpoint(a: Any, b: Any):
    """The point halfway between ``a`` and ``b`` (works on lists of points too)."""
    A, B = _coords(a), _coords(b)
    m = (A + B) / 2
    return _from_coords(m)


def angle(a: Any, b: Any, c: Any) -> float:
    """The angle ∠abc at vertex ``b``, in radians (0 to π)."""
    A, B, C = _coords(a), _coords(b), _coords(c)
    u, v = A - B, C - B
    cosv = np.dot(u, v) / (np.hypot(*u) * np.hypot(*v))
    return float(np.arccos(np.clip(cosv, -1, 1)))


def translate(obj: Any, v: Any, dy: float | None = None):
    """Shift by a vector: ``translate(obj, (1, 2))`` or ``translate(obj, 1, 2)``."""
    off = np.array([float(v), float(dy)]) if dy is not None else np.array(_vec(v))
    return _transform(obj, lambda p: p + off)


def rotate(obj: Any, theta: float, about: Any = (0, 0)):
    """Rotate counter-clockwise by ``theta`` radians about a point."""
    c, s = math.cos(theta), math.sin(theta)
    o = np.array(_xy(about))
    R = np.array([[c, -s], [s, c]])
    return _transform(obj, lambda p: (p - o) @ R.T + o)


def dilate(obj: Any, k: float, about: Any = (0, 0)):
    """Scale by ``k`` about a point."""
    o = np.array(_xy(about))
    return _transform(obj, lambda p: (p - o) * k + o, scale=k)


def reflect(obj: Any, across: Any):
    """Mirror across a line, segment or ray (anything with two points ``a`` and ``b``)."""
    if not isinstance(across, Segment):
        raise TypeError("reflect(obj, across): `across` must be a line, segment or ray")
    a = np.array([across.a.x, across.a.y])
    d = np.array([across.b.x - across.a.x, across.b.y - across.a.y])
    d = d / np.hypot(*d)

    def f(p):
        rel = p - a
        proj = np.outer(rel @ d, d) if rel.ndim == 2 else (rel @ d) * d
        return a + 2 * proj - rel

    return _transform(obj, f)


def _transform(obj: Any, f, scale: float = 1.0):
    if isinstance(obj, Point):
        p = f(np.array([obj.x, obj.y]))
        return Point(float(p[0]), float(p[1]))
    if isinstance(obj, PointArray):
        return PointArray(f(obj._data))
    if isinstance(obj, _Shape):
        return obj._with(f(obj._pts()), scale)
    if _is_pair(obj):
        p = f(np.array(obj, dtype=float))
        return (float(p[0]), float(p[1]))
    arr = np.asarray(obj, dtype=float)
    if arr.ndim == 2 and arr.shape[1] == 2:
        return f(arr)
    raise TypeError(f"can't transform {type(obj).__name__}")


# --------------------------------------------------------------------------------------------
# helpers


def _is_pair(v: Any) -> bool:
    return (
        isinstance(v, (tuple, list, np.ndarray))
        and len(v) == 2
        and all(is_number(c) or isinstance(c, (float, int)) for c in v)
    )


def _xy(p: Any) -> tuple[float, float]:
    if isinstance(p, Point):
        return p.x, p.y
    if isinstance(p, Vector):
        return p.dx, p.dy
    if is_number(p):
        raise TypeError("expected a point like (x, y), got a single number")
    seq = list(p)
    if len(seq) != 2:
        raise ValueError(f"expected a point (x, y), got {len(seq)} values")
    return float(seq[0]), float(seq[1])


def _vec(v: Any) -> tuple[float, float]:
    return _xy(v)


def _offset(other: Any, n: int) -> np.ndarray:
    if isinstance(other, PointArray):
        if len(other) != n:
            raise ValueError("PointArrays must be the same length to add")
        return other._data
    return np.array(_xy(other))


def _coords(v: Any) -> np.ndarray:
    if isinstance(v, PointArray):
        return v._data
    if isinstance(v, Point):
        return np.array([v.x, v.y])
    arr = np.asarray(v, dtype=float)
    if arr.shape == (2,) or (arr.ndim == 2 and arr.shape[1] == 2):
        return arr
    if isinstance(v, (list, tuple)) and v and isinstance(v[0], Point):
        return np.array([[p.x, p.y] for p in v])
    raise ValueError("expected a point or a list of points")


def _index_array(idx: Any):
    if isinstance(idx, slice):
        return idx
    arr = np.asarray(idx)
    if arr.dtype == bool:
        return arr
    return arr.astype(int)


def _from_coords(m: np.ndarray):
    if m.ndim == 1:
        return Point(float(m[0]), float(m[1]))
    return PointArray(m)
