"""``threo.plot`` and the plottable descriptions (curves, polar, implicit, inequalities…)."""

from __future__ import annotations

import inspect
import math
from collections.abc import Callable
from typing import Any

import numpy as np

from . import _polar as PO
from . import _sampling as S
from ._runtime import RT, Viewport, in_kernel
from ._util import is_number
from .dist import Distribution
from .geometry import Circle, Line, Point, PointArray, Polygon, Ray, Segment, Vector, _is_pair
from .image import Image
from .ink import Ink
from .nn import Module
from .observable import Observable
from .regress import Fit
from .scene import Plot
from .style import resolve

# --------------------------------------------------------------------------------------------
# Plottable descriptions


class Plottable:
    """Base class for things that only exist to be drawn."""


class Curve(Plottable):
    def __init__(self, fx: Callable, fy: Callable, t: tuple[float, float] = (0, 1), samples: int = 1200):
        self.fx, self.fy, self.t, self.samples = fx, fy, (float(t[0]), float(t[1])), int(samples)

    def __repr__(self):
        return f"curve(t from {self.t[0]:g} to {self.t[1]:g})"


class Polar(Plottable):
    def __init__(self, r: Callable, theta: tuple[float, float] = (0, 2 * math.pi), samples: int | None = None):
        self.r, self.theta = r, PO.check_range(theta)
        self.samples = None if samples is None else int(samples)

    def __repr__(self):
        return "polar(r(θ))"


class PolarEquation(Plottable):
    """The points whose polar coordinates satisfy an equation in r and θ."""

    def __init__(self, f: Callable, theta: tuple[float, float] = (0, 2 * math.pi)):
        self.f, self.theta = S.equation_field(f), PO.check_range(theta)

    def __repr__(self):
        return "polar equation in r and θ"


class PolarRegion(Plottable):
    """The points whose polar coordinates (r ≥ 0) satisfy an inequality in r and θ."""

    def __init__(self, pred: Callable, theta: tuple[float, float] = (0, 2 * math.pi)):
        self.pred, self.theta = pred, PO.check_range(theta)

    def __repr__(self):
        return "polar region"


class XFunc(Plottable):
    def __init__(self, g: Callable):
        self.g = g

    def __repr__(self):
        return "x = g(y)"


class Implicit(Plottable):
    def __init__(self, f: Callable, rhs: Callable | float | None = None):
        if rhs is None:
            self.f = S.equation_field(f)  # f(x, y) = 0, or an equation lhs == rhs
        elif callable(rhs):
            self.f = lambda x, y: f(x, y) - rhs(x, y)
        else:
            self.f = lambda x, y: f(x, y) - rhs

    def __repr__(self):
        return "implicit f(x, y) = 0"


class Inequality(Plottable):
    def __init__(self, pred: Callable):
        self.pred = pred

    def __repr__(self):
        return "inequality region"


class Label(Plottable):
    def __init__(self, text: str, at: Any):
        self.text = str(text)
        self.at = at

    def __repr__(self):
        return f"label({self.text!r})"


class Histogram(Plottable):
    def __init__(self, data: Any, width: float | None = None, bins: int | None = None, density: bool = False):
        arr = np.asarray(data, dtype=float)
        arr = arr[np.isfinite(arr)]
        if width is not None:
            lo = math.floor(arr.min() / width) * width if arr.size else 0
            hi = math.ceil(arr.max() / width) * width if arr.size else width
            if hi <= lo:
                hi = lo + width
            edges = np.arange(lo, hi + width * 0.5, width)
        else:
            edges = np.histogram_bin_edges(arr, bins=bins or "auto")
        counts, edges = np.histogram(arr, bins=edges, density=density)
        self.counts, self.edges = counts.astype(float), edges

    def __repr__(self):
        return f"histogram({len(self.counts)} bins)"


def curve(fx: Callable, fy: Callable, t: tuple[float, float] = (0, 1), samples: int = 1200) -> Curve:
    """Parametric curve ``(fx(t), fy(t))`` for t in the given range."""
    return Curve(fx, fy, t, samples)


def polar(r: Callable, theta: tuple[float, float] = (0, 2 * math.pi),
          samples: int | None = None) -> Polar | PolarEquation | PolarRegion:
    """A polar curve ``r = f(θ)`` for θ in ``theta`` (one turn unless you give another range, so
    ``polar(lambda th: th, theta=(0, 6*threo.pi))`` is a spiral with three turns).

    Given a function of r and θ instead, it draws the equation (``lambda r, th: r**2 == 4*cos(2*th)``),
    the curve where an expression is 0, or shades the region of an inequality
    (``lambda r, th: r < 1 + cos(th)``). ``plot`` does this by itself for a function whose
    arguments are named ``theta`` (or ``θ``, ``th``), or ``r`` and ``theta``. Curves and equations
    allow negative r, like a textbook (r = cos 2θ has four petals); regions use r ≥ 0.

    ``samples`` fixes the number of points on a curve; by default it follows the zoom.
    """
    form = _polar_form(r)
    if form is None and callable(r) and _two_variables(r):
        form = "r_theta"
    if form in ("r_theta", "theta_r"):
        return _polar_2d(r, form, theta)
    return Polar(r, theta, samples)


def _polar_2d(f: Callable, form: str, theta: tuple[float, float]) -> PolarEquation | PolarRegion:
    g = f if form == "r_theta" else (lambda r, th: f(th, r))
    if S.xy_kind(g) == "inequality":
        return PolarRegion(g, theta)
    return PolarEquation(g, theta)


_THETA = ("theta", "θ", "th")


def _polar_form(f: Any) -> str | None:
    """How a function's argument names say it is polar: ``"theta"`` for f(θ) (a polar curve),
    ``"r_theta"`` / ``"theta_r"`` for a function of r and θ, otherwise None."""
    if not callable(f):
        return None
    try:
        params = inspect.signature(f).parameters.values()
    except (TypeError, ValueError):
        return None
    kinds = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params):
        return None
    names = [p.name for p in params if p.kind in kinds and p.default is inspect.Parameter.empty]
    if len(names) == 1 and names[0] in _THETA:
        return "theta"
    if len(names) == 2:
        if names[0] == "r" and names[1] in (*_THETA, "t"):
            return "r_theta"
        if names[1] == "r" and names[0] in (*_THETA, "t"):
            return "theta_r"
    return None


def xfunc(g: Callable) -> XFunc:
    """A curve ``x = g(y)``."""
    return XFunc(g)


def implicit(f: Callable, rhs: Callable | float | None = None) -> Implicit:
    """The curve ``f(x, y) = 0``, ``f(x, y) = rhs``, or an equation such as
    ``lambda x, y: x**2 + 3*y**4 == 2``. ``plot`` does this by itself for a function of x and y."""
    return Implicit(f, rhs)


def inequality(pred: Callable) -> Inequality:
    """Shade the region where ``pred(x, y)`` is true, e.g. ``lambda x, y: y > x**2``."""
    return Inequality(pred)


def label(text: str, at: Any) -> Label:
    """Text placed at a point."""
    return Label(text, at)


def histogram(data: Any, width: float | None = None, bins: int | None = None, density: bool = False) -> Histogram:
    """A histogram of ``data`` with bars of the given ``width`` (or ``bins`` bars)."""
    return Histogram(data, width, bins, density)


# --------------------------------------------------------------------------------------------
# plot()


def plot(*objs: Any, color: str | None = None, size: float | None = None, opacity: float | None = None,
         width: float | None = None, line: str | None = None, fill: float | bool | None = None,
         label: str | None = None, drag: str | bool | None = "auto", hidden: bool = False,
         connect: bool = False):
    """Draw something on the graph and return a handle you can restyle.

    Accepts points, point arrays, ``(x, y)`` tuples, lists of points, functions ``y = f(x)``,
    functions of x and y (``lambda x, y: x**2 + 3*y**4 == 2`` draws that curve, an expression
    draws where it is 0, and ``lambda x, y: y < x**2`` shades a region), shapes (segment, line,
    ray, vector, polygon, circle), ``curve``, ``polar``, ``xfunc``,
    ``implicit``, ``inequality``, ``label``, ``histogram``, ``image``, distributions and
    regression fits.
    ``plot(X, Y)`` plots two coordinate lists as points.

    Functions whose arguments are named ``theta`` (or ``θ``, ``th``) are polar: ``lambda theta: 1 +
    cos(theta)`` is the curve r = 1 + cos θ, and ``lambda r, theta: r < 2`` shades a disc (see
    ``polar``).

    Style: ``color``, ``size`` (point diameter, px), ``width`` (line width, px), ``line``
    ("solid", "dashed", "dotted"), ``opacity``, ``fill`` (fill opacity), ``label`` (text, or
    True to show coordinates), ``drag`` ("xy", "x", "y", "r" along the ray from the origin,
    "theta" around the circle about the origin, or False), ``hidden``.
    ``connect=True`` joins a list of points with a line, in order (it grows as the list does).
    """
    if not objs:
        raise TypeError("plot() needs something to draw")
    if len(objs) == 2 and _is_coord_list(objs[0]) and _is_coord_list(objs[1]):
        from .geometry import pointarray

        source: Any = pointarray(objs[0], objs[1])
        return _make(source, "polyline" if connect else "points", color, size, opacity, width, line, fill,
                     label, None if drag == "auto" or connect else drag, hidden)
    if connect:
        if len(objs) != 1:
            raise TypeError("plot(..., connect=True) takes one list of points (or two coordinate lists)")
        from .geometry import PointArray, pointarray

        source = objs[0] if isinstance(objs[0], PointArray) else pointarray(objs[0])
        return _make(source, "polyline", color, size, opacity, width, line, fill, label, None, hidden)
    if len(objs) > 1:
        return [plot(o, color=color, size=size, opacity=opacity, width=width, line=line, fill=fill,
                     label=label, drag=drag, hidden=hidden) for o in objs]
    obj = objs[0]
    kind, source, default_drag = _classify(obj)
    if kind == "many":
        return [plot(o, color=color, size=size, opacity=opacity, width=width, line=line, fill=fill,
                     label=label, drag=drag, hidden=hidden) for o in source]
    return _make(source, kind, color, size, opacity, width, line, fill, label,
                 default_drag if drag == "auto" else drag, hidden)


def _make(source, kind, color, size, opacity, width, line, fill, label, drag, hidden) -> Plot:
    if fill is True:
        fill = 0.35
    elif fill is False:
        fill = 0.0
    if label is True:
        label = "coords"
    if drag is True:
        drag = "xy"
    if drag is False:
        drag = None
    if drag == "θ":
        drag = "theta"
    if drag not in (None, "auto", "xy", "x", "y", "r", "theta"):
        raise ValueError(f'drag must be "xy", "x", "y", "r", "theta" or False, not {drag!r}')
    # a picture brings its own colours: it doesn't take one from the palette
    hue = resolve(color or "#262626", 0) if kind == "image" else resolve(color, RT.next_color_index())
    style = {
        "color": hue,
        "size": size,
        "opacity": opacity,
        "width": width,
        "line": line,
        "fill": fill,
        "label": label,
        "drag": drag if kind == "points" else None,
        "hidden": True if hidden else None,
    }
    ser, vdep = _SERIALIZERS[kind]
    if isinstance(source, (Polar, PolarEquation)):
        vdep = True  # sampled for the angles in view, at the current zoom
    h = Plot(source, kind, style, ser, viewport_dependent=vdep)
    RT.scene.add(h)
    _note_local_plot()
    return h


def _classify(obj: Any) -> tuple[str, Any, str | None]:
    if isinstance(obj, Plot):
        raise TypeError("that is already a plot handle; change its style instead (h.color = …)")
    if isinstance(obj, Point):
        return "points", obj, "xy"
    if isinstance(obj, Ink):
        return "ink", obj, None
    if isinstance(obj, Image):
        return "image", obj, None
    if isinstance(obj, PointArray):
        return "points", obj, "xy"
    if isinstance(obj, Vector):
        return "vector", obj, None
    if isinstance(obj, (Line, Ray, Segment)):
        return "line", obj, None
    if isinstance(obj, Polygon):
        return "polygon", obj, None
    if isinstance(obj, Circle):
        return "circle", obj, None
    if isinstance(obj, (Curve, Polar, PolarEquation)):
        return "polyline", obj, None
    if isinstance(obj, PolarRegion):
        return "region", obj, None
    if isinstance(obj, XFunc):
        return "fn", obj, None
    if isinstance(obj, Implicit):
        return "implicit", obj, None
    if isinstance(obj, Inequality):
        return "region", obj, None
    if isinstance(obj, Label):
        return "label", obj, None
    if isinstance(obj, Histogram):
        return "bars", obj, None
    if isinstance(obj, Distribution):
        return ("bars" if obj.discrete else "fn"), obj, None
    if isinstance(obj, Fit):
        return "fn", obj, None
    if isinstance(obj, _ClassRegion):
        return "region", obj, None
    if isinstance(obj, Module):
        return _classify_model(obj)
    form = _polar_form(obj)
    if form == "theta":
        return "polyline", Polar(obj), None
    if form is not None:
        return _classify(_polar_2d(obj, form, (0, 2 * math.pi)))
    if callable(obj) and _two_variables(obj):
        # like Desmos: an equation or expression in x and y is a curve, an inequality a region
        if S.xy_kind(obj) == "inequality":
            return "region", Inequality(obj), None
        return "implicit", Implicit(obj), None
    if callable(obj):
        return "fn", obj, None
    if _is_pair(obj):
        return "points", Point(float(obj[0]), float(obj[1])), None
    shapes = (Plottable, Segment, Polygon, Circle, Point, PointArray, Distribution, Fit)
    if isinstance(obj, (list, tuple)) and obj and all(isinstance(o, shapes) or callable(o) for o in obj):
        return "many", list(obj), None
    if isinstance(obj, (list, tuple, np.ndarray)):
        rows = [[p.x, p.y] if isinstance(p, Point) else p for p in obj]
        arr = np.asarray(rows, dtype=float) if len(obj) else np.zeros((0, 2))
        if arr.ndim == 2 and arr.shape[1] == 2:
            return "points", PointArray(arr), None
        if arr.ndim == 1:
            raise TypeError("to plot a list of numbers, pair it with another list: threo.plot(X, Y)")
    raise TypeError(f"threo.plot can't draw a {type(obj).__name__}")


def _classify_model(m: Module) -> tuple[str, Any, str | None]:
    """A network of x is a curve; a classifier of (x, y) is the region it calls class 1, or one
    region per class when it has several outputs."""
    n_in, n_out = m.n_in, m.n_out
    if n_in == 1 and n_out == 1:
        return "fn", m, None
    if n_in == 2 and n_out == 1:
        return "region", m, None
    if n_in == 2 and n_out:
        return "many", [_ClassRegion(m, k) for k in range(n_out)], None
    raise TypeError(f"threo.plot draws networks with 1 input (a curve) or 2 inputs (regions); this one has {n_in}")


class _ClassRegion(Plottable, Observable):
    """Where a classifier picks class ``k``. Redraws whenever the model learns."""

    def __init__(self, model: Module, k: int):
        self.model, self.k = model, k

    _version = property(lambda self: self.model._version)  # type: ignore[assignment]
    _stable_plot = True  # what it draws depends only on the model (see Plot.key)

    def __eq__(self, other):
        return isinstance(other, _ClassRegion) and other.model is self.model and other.k == self.k

    def __hash__(self):
        return hash((id(self.model), self.k))

    def __repr__(self):
        return f"class {self.k} region"


def _model_field(src: Any) -> Callable:
    """A network as a field over (x, y): positive where it picks the class, with a smooth margin
    (the score), so the boundary is traced exactly."""
    model, k = (src.model, src.k) if isinstance(src, _ClassRegion) else (src, None)

    def field(x: Any, y: Any) -> np.ndarray:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        out = model.predict(np.column_stack([x.ravel(), y.ravel()]))
        if k is None:
            m = out[:, 0]
        else:
            m = out[:, k] - np.delete(out, k, axis=1).max(axis=1)
        return m.reshape(x.shape)

    return field


def _two_variables(f: Callable) -> bool:
    """A function of exactly two required arguments, such as ``lambda x, y: ...``."""
    try:
        params = inspect.signature(f).parameters.values()
    except (TypeError, ValueError):
        return False
    kinds = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    required = [p for p in params if p.kind in kinds and p.default is inspect.Parameter.empty]
    return len(required) == 2 and not any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)


def _is_coord_list(v: Any) -> bool:
    if isinstance(v, (Point, PointArray)) or is_number(v):
        return False
    if hasattr(v, "_threo_value"):
        v = v._threo_value()
    try:
        arr = np.asarray(v, dtype=float)
    except (TypeError, ValueError):
        return False
    return arr.ndim == 1


# --------------------------------------------------------------------------------------------
# serializers: Plot -> protocol data


def _ser_points(h: Plot) -> dict:
    src = h.source
    if isinstance(src, Point):
        return {"xs": np.array([src.x]), "ys": np.array([src.y])}
    d = src._data
    return {"xs": np.ascontiguousarray(d[:, 0]), "ys": np.ascontiguousarray(d[:, 1])}


def _ser_ink(h: Plot) -> dict:
    """Every stroke in one array, with NaN between strokes."""
    parts: list[np.ndarray] = []
    for s in h.source._strokes:
        if parts:
            parts.append(np.full((1, 2), np.nan))
        parts.append(s)
    d = np.vstack(parts) if parts else np.zeros((0, 2))
    return {"xs": np.ascontiguousarray(d[:, 0]), "ys": np.ascontiguousarray(d[:, 1])}


def _ser_fn(h: Plot) -> dict:
    src = h.source
    if isinstance(src, XFunc):
        ys, xs = S.sample_function(src.g, "y", errs=h.errors)
        return {"axis": "y", "xs": xs, "ys": ys}
    if isinstance(src, Distribution):
        xs, ys = S.sample_function(src.pdf, "x", domain=src.plot_domain(), errs=h.errors)
        return {"axis": "x", "xs": xs, "ys": ys}
    if isinstance(src, Module):
        xs, ys = S.sample_function(lambda t: src.predict(np.reshape(t, (-1, 1)))[:, 0].reshape(np.shape(t)),
                                   "x", errs=h.errors)
        return {"axis": "x", "xs": xs, "ys": ys}
    f = src if callable(src) else None
    if f is None:
        raise TypeError("not a function")
    xs, ys = S.sample_function(f, "x", errs=h.errors)
    return {"axis": "x", "xs": xs, "ys": ys}


def _ser_polyline(h: Plot) -> dict:
    src = h.source
    if isinstance(src, PointArray):
        d = src._data
        return {"xs": np.ascontiguousarray(d[:, 0]), "ys": np.ascontiguousarray(d[:, 1]), "closed": False}
    if isinstance(src, Curve):
        ts = np.linspace(src.t[0], src.t[1], src.samples)
        xs = S.eval_vectorized(src.fx, ts, h.errors)
        ys = S.eval_vectorized(src.fy, ts, h.errors)
    elif isinstance(src, PolarEquation):
        xs, ys = PO.contour(src.f, src.theta, h.errors)
    else:
        xs, ys = PO.sample_curve(src.r, src.theta, src.samples, h.errors)
    return {"xs": xs, "ys": ys, "closed": False}


def _ser_line(h: Plot) -> dict:
    s = h.source
    extend = "both" if isinstance(s, Line) else "end" if isinstance(s, Ray) else "none"
    return {"x1": s.a.x, "y1": s.a.y, "x2": s.b.x, "y2": s.b.y, "extend": extend}


def _ser_vector(h: Plot) -> dict:
    s = h.source
    return {"x1": s.a.x, "y1": s.a.y, "x2": s.b.x, "y2": s.b.y}


def _ser_polygon(h: Plot) -> dict:
    d = h.source.vertices._data
    return {"xs": np.ascontiguousarray(d[:, 0]), "ys": np.ascontiguousarray(d[:, 1])}


def _ser_circle(h: Plot) -> dict:
    c = h.source
    return {"cx": c.center.x, "cy": c.center.y, "r": c.r}


def _ser_label(h: Plot) -> dict:
    lb = h.source
    from .geometry import _xy

    x, y = _xy(lb.at)
    return {"x": x, "y": y, "text": lb.text}


def _ser_implicit(h: Plot) -> dict:
    return S.sample_grid(h.source.f, 5.0, h.errors)


def _ser_region(h: Plot) -> dict:
    if isinstance(h.source, (Module, _ClassRegion)):
        # a coarser grid keeps a training network at full frame rate; the field is smooth, so
        # the traced boundary stays sharp
        return S.sample_region(_model_field(h.source), 8.0, h.errors)
    if isinstance(h.source, PolarRegion):
        return S.sample_region(PO.region_field(h.source.pred, h.source.theta, h.errors), 4.0, h.errors)
    return S.sample_region(h.source.pred, 4.0, h.errors)


def _ser_bars(h: Plot) -> dict:
    src = h.source
    if isinstance(src, Histogram):
        e = src.edges
        return {"xs": (e[:-1] + e[1:]) / 2, "heights": src.counts, "width": float(e[1] - e[0]) if len(e) > 1 else 1.0}
    lo, hi = src.plot_domain()
    ks = np.arange(math.floor(lo), math.ceil(hi) + 1, dtype=float)
    return {"xs": ks, "heights": np.asarray(src.pdf(ks), dtype=float), "width": 0.8}


def _ser_image(h: Plot) -> dict:
    im = h.source
    xmin, xmax, ymin, ymax = im.extent
    return {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax, "nx": im.width, "ny": im.height,
            "rgba": im._rgba.reshape(-1), "smooth": im.smooth}


_SERIALIZERS: dict[str, tuple[Callable[[Plot], dict], bool]] = {
    "points": (_ser_points, False),
    "ink": (_ser_ink, False),
    "fn": (_ser_fn, True),
    "polyline": (_ser_polyline, False),
    "line": (_ser_line, False),
    "vector": (_ser_vector, False),
    "polygon": (_ser_polygon, False),
    "circle": (_ser_circle, False),
    "label": (_ser_label, False),
    "implicit": (_ser_implicit, True),
    "region": (_ser_region, True),
    "bars": (_ser_bars, False),
    "image": (_ser_image, False),
}


# --------------------------------------------------------------------------------------------
# viewport, clearing, showing


def viewport(xmin: float | None = None, xmax: float | None = None, ymin: float | None = None,
             ymax: float | None = None) -> Viewport:
    """Set the visible area, or with no arguments return the current one.

    Inside 3odesic the view only jumps when these numbers change, so panning by hand is kept.
    """
    if xmin is None:
        return RT.viewport
    if xmax is None or ymin is None or ymax is None:
        raise TypeError("viewport(xmin, xmax, ymin, ymax) needs all four numbers")
    if xmax <= xmin or ymax <= ymin:
        raise ValueError("viewport: need xmin < xmax and ymin < ymax")
    vp = (float(xmin), float(xmax), float(ymin), float(ymax))
    RT.set_setting("viewport", list(vp))
    if not in_kernel():
        RT.set_viewport(*vp)
    return Viewport(*vp)


def grid(show: bool = True, axes: bool = True, polar: bool = False) -> None:
    """Show or hide the grid lines and axes. ``polar=True`` draws a polar grid: circles about
    the origin and rays every π/12, with the angles labelled."""
    RT.set_setting("grid", bool(show))
    RT.set_setting("axes", bool(axes))
    RT.set_setting("polar", bool(polar))


def clear() -> None:
    """Remove plots: inside 3odesic, those made by the current cell; elsewhere, everything."""
    from ._runtime import current

    ctx = current()
    if ctx is not None:
        RT.scene.remove_owner(ctx.cell_id)
    else:
        RT.scene.clear()


def scene() -> dict:
    """The whole scene as a protocol dictionary (what the renderer draws)."""
    _auto_viewport()
    return RT.scene.snapshot()


def show(path: str | None = None, open_browser: bool = True):
    """Show the graph: inline in Jupyter, otherwise in a browser tab (a standalone HTML file).

    Returns the HTML file's path (or None inside 3odesic, where the graph is always live).
    """
    if in_kernel():
        return None
    from .backends import show as backend_show

    _auto_viewport()
    RT.shown = True
    return backend_show(path=path, open_browser=open_browser)


def _auto_viewport() -> None:
    """Without an explicit viewport, fit the data (or use -10…10)."""
    if "viewport" in RT.settings:
        return
    xs, ys = [], []
    for h in RT.scene.plots.values():
        src = h.source
        try:
            if h.kind == "points":
                d = np.asarray(src, dtype=float).reshape(-1, 2)
                xs.extend(d[:, 0])
                ys.extend(d[:, 1])
            elif h.kind == "polygon":
                d = src.vertices._data
                xs.extend(d[:, 0])
                ys.extend(d[:, 1])
            elif h.kind in ("line", "vector"):
                xs += [src.a.x, src.b.x]
                ys += [src.a.y, src.b.y]
            elif h.kind == "circle":
                xs += [src.center.x - src.r, src.center.x + src.r]
                ys += [src.center.y - src.r, src.center.y + src.r]
            elif h.kind == "image":
                xmin, xmax, ymin, ymax = src.extent
                xs += [xmin, xmax]
                ys += [ymin, ymax]
        except Exception:  # noqa: BLE001
            continue
    xs = [v for v in xs if math.isfinite(v)]
    ys = [v for v in ys if math.isfinite(v)]
    if not xs:
        RT.set_viewport(-10, 10, -7.5, 7.5)
        return
    x0, x1, y0, y1 = float(min(xs)), float(max(xs)), float(min(ys)), float(max(ys))
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    size = max(w, h, 1e-6)
    pad = 0.12 * size
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = size / 2 + pad
    RT.set_viewport(cx - half, cx + half, cy - half, cy + half)
    RT.settings.setdefault("viewport", [cx - half, cx + half, cy - half, cy + half])


def _note_local_plot() -> None:
    if not in_kernel():
        from .backends import note_plot

        note_plot()
