"""threo: Desmos-style math, data and live plotting for Python.

The standard library of 3odesic. Inside 3odesic it is pre-imported in every cell and plots draw
live as you type. Elsewhere, ``threo.plot`` collects a scene that opens in your browser (or inline
in Jupyter) with the same renderer.

    X = threo.unirandom(100, 0, 1)
    Y = threo.unirandom(100, 0, 1)
    P = threo.pointarray(X, Y)
    threo.plot(P)
"""

from __future__ import annotations

from . import nn as nn  # threo.nn: small neural networks
from ._rng import reroll, seed
from .calculus import derivative, integral, product, summation
from .controls import Button, Slider, State, button, slider, state
from .dist import Distribution, binomialdist, normaldist, poissondist, tdist, uniformdist
from .dynamics import frame, keydown, loop, on_click, on_drag, on_key, sleep
from .functions import Fn, fn
from .image import Image, image
from .geometry import (
    Circle,
    Line,
    Point,
    PointArray,
    Polygon,
    Ray,
    Segment,
    Vector,
    angle,
    circle,
    dilate,
    distance,
    line,
    midpoint,
    nearest,
    point,
    pointarray,
    polarpoint,
    polygon,
    ray,
    reflect,
    rotate,
    segment,
    translate,
    vector,
)
from .files import fetch
from .ink import Ink, ink
from .lists import count, join, length, repeat, seq, sort, total, unique
from .models import Model, model
from .numtheory import (
    arccos,
    arccosh,
    arccot,
    arccsc,
    arcsec,
    arcsin,
    arcsinh,
    arctan,
    arctan2,
    arctanh,
    ceil,
    cos,
    cosh,
    cot,
    csc,
    e,
    exp,
    factorial,
    floor,
    gcd,
    inf,
    lcm,
    ln,
    log,
    mod,
    nCr,
    nPr,
    pi,
    sec,
    sign,
    sin,
    sinh,
    sqrt,
    tan,
    tanh,
    tau,
)
from .numtheory import abs as abs  # noqa: A004 - Desmos name; not in __all__
from .numtheory import round as round  # noqa: A004 - Desmos name; not in __all__
from .plotting import (
    clear,
    curve,
    grid,
    histogram,
    implicit,
    inequality,
    label,
    plot,
    polar,
    scene,
    show,
    viewport,
    xfunc,
)
from .random import choice, normrandom, randint, shuffle, unirandom
from .regress import Fit, expreg, linreg, logreg, polyreg, powreg, regress
from .scene import Plot
from .stats import (
    corr,
    cov,
    covp,
    mad,
    mean,
    median,
    quantile,
    quartile,
    spearman,
    stats,
    stddev,
    stddevp,
    stdev,
    stdevp,
    var,
    varp,
)
from .style import COLORS, hsv, rgb

__version__ = "0.3.4"


def min(*values):  # noqa: A001 - Desmos name
    """Smallest value: ``min(L)`` or ``min(a, b, …)``."""
    import numpy as _np

    if len(values) == 1:
        return _np.min(_np.asarray(values[0], dtype=float)).item()
    return _np.min(_np.asarray(values, dtype=float)).item()


def max(*values):  # noqa: A001 - Desmos name
    """Largest value: ``max(L)`` or ``max(a, b, …)``."""
    import numpy as _np

    if len(values) == 1:
        return _np.max(_np.asarray(values[0], dtype=float)).item()
    return _np.max(_np.asarray(values, dtype=float)).item()


# `from threo import *` is safe: names that shadow builtins (min, max, round, abs) are left out.
__all__ = [
    # random
    "unirandom", "normrandom", "randint", "choice", "shuffle", "seed", "reroll",
    # lists
    "seq", "sort", "unique", "join", "length", "total", "count", "repeat",
    # statistics
    "mean", "median", "quantile", "quartile", "stdev", "stdevp", "stddev", "stddevp", "var", "varp",
    "mad", "cov", "covp", "corr", "spearman", "stats",
    # distributions
    "normaldist", "tdist", "binomialdist", "poissondist", "uniformdist", "Distribution",
    # regression
    "regress", "linreg", "polyreg", "expreg", "logreg", "powreg", "Fit",
    # calculus
    "derivative", "integral", "summation", "product", "fn", "Fn",
    # numbers and functions
    "gcd", "lcm", "mod", "nCr", "nPr", "factorial", "sign", "floor", "ceil", "sqrt", "exp", "ln",
    "log", "sin", "cos", "tan", "sec", "csc", "cot", "arcsin", "arccos", "arctan", "arctan2",
    "arcsec", "arccsc", "arccot", "sinh", "cosh", "tanh", "arcsinh", "arccosh", "arctanh",
    "pi", "e", "tau", "inf",
    # geometry
    "point", "pointarray", "polarpoint", "vector", "segment", "line", "ray", "polygon", "circle", "distance",
    "midpoint", "nearest", "angle", "translate", "rotate", "dilate", "reflect",
    "Point", "PointArray", "Segment", "Line", "Ray", "Vector", "Polygon", "Circle",
    # plotting
    "plot", "curve", "polar", "xfunc", "implicit", "inequality", "label", "histogram", "image",
    "viewport", "grid", "clear", "show", "scene", "Plot", "Image",
    # colours
    "rgb", "hsv", "COLORS",
    # reactivity and widgets
    "state", "slider", "button", "State", "Slider", "Button",
    "loop", "frame", "sleep", "on_drag", "on_click", "on_key", "keydown",
    # handwriting
    "ink", "Ink", "model", "Model",
    # files
    "fetch",
]
