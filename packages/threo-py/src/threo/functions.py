"""Functions you can do math with, as in Desmos: ``f**2``, ``3*f + 1``, ``f + g``, ``sin(f)``.

    def f(x):
        return x**2 - 1

    threo.plot(f**2)                 # same f, plotted squared
    threo.plot(a * f, color="red")   # and scaled, as many times as you like
    threo.plot(threo.sin(f))         # numpy functions apply too
    threo.plot(f @ g)                # composition: f(g(x))

Inside 3odesic every top-level ``def`` (and ``name = lambda …``) is made one of these
automatically. In plain Python, decorate the function with ``@threo.fn``.
"""

from __future__ import annotations

import functools
import inspect
import operator
import types
from collections.abc import Callable
from typing import Any

import numpy as np

from ._util import fmt_num


class Fn:
    """A function that still calls exactly like the original, but also combines with numbers,
    other functions and numpy functions into new functions."""

    def __init__(self, f: Callable, name: str | None = None, compound: bool = False, derived: bool = False):
        self._f = f
        functools.update_wrapper(self, f)
        if name is not None:
            self.__name__ = self.__qualname__ = name
        self._compound = compound  # an operator expression: bracket it inside another one
        self._derived = derived or compound  # built from other functions: its name says it all

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._f(*args, **kwargs)

    def __get__(self, obj: Any, objtype: Any = None) -> Any:
        # behave like a plain function when stored on a class
        return self if obj is None else types.MethodType(self, obj)

    def __repr__(self) -> str:
        try:
            params = str(inspect.signature(self))
        except (TypeError, ValueError):
            params = "(…)"
        return self.__name__ if self._derived else f"{self.__name__}{params}"

    # numpy functions (np.sin, threo.exp, …) applied to a function make a new function
    def __array_ufunc__(self, ufunc: np.ufunc, method: str, *inputs: Any, **kwargs: Any) -> Any:
        if method != "__call__" or "out" in kwargs:
            return NotImplemented
        parts = [(_bare(i) if len(inputs) == 1 else _label(i)) if isinstance(i, Fn) else _const(i) for i in inputs]

        def h(*a: Any, **k: Any) -> Any:
            return ufunc(*[i(*a, **k) if isinstance(i, Fn) else i for i in inputs], **kwargs)

        return _derive(self, h, f"{ufunc.__name__}({', '.join(parts)})", compound=False)

    def __matmul__(self, g: Any) -> Fn:
        if not callable(g):
            return NotImplemented

        def h(*a: Any, **k: Any) -> Any:
            return self._f(g(*a, **k))

        return _derive(g if isinstance(g, Fn) else self, h, f"{_label(self)}({_bare(g)})", compound=False)

    def __rmatmul__(self, g: Any) -> Fn:
        if not callable(g):
            return NotImplemented

        def h(*a: Any, **k: Any) -> Any:
            return g(self._f(*a, **k))

        return _derive(self, h, f"{_label(g)}({_bare(self)})", compound=False)

    def __neg__(self) -> Fn:
        return _derive(self, lambda *a, **k: -self._f(*a, **k), f"-{_label(self)}")

    def __pos__(self) -> Fn:
        return self

    def __abs__(self) -> Fn:
        return _derive(self, lambda *a, **k: abs(self._f(*a, **k)), f"abs({self.__name__})", compound=False)


def _label(f: Any) -> str:
    if isinstance(f, Fn):
        return f"({f.__name__})" if f._compound else f.__name__
    return getattr(f, "__name__", "f")


def _bare(f: Any) -> str:
    """A function's name with no brackets (it is going inside a call)."""
    return getattr(f, "__name__", "f")


def _const(c: Any) -> str:
    try:
        return fmt_num(c, 6)
    except Exception:  # noqa: BLE001
        return type(c).__name__


def _derive(base: Any, h: Callable, name: str, compound: bool = True) -> Fn:
    """A new Fn computing ``h`` that keeps the parameter names of ``base`` (so it still plots,
    and still works in ``regress``, ``implicit`` and the rest)."""
    try:
        h.__signature__ = inspect.signature(base)  # type: ignore[attr-defined]
    except (TypeError, ValueError):
        pass
    return Fn(h, name=name, compound=compound, derived=True)


def _binary(op: Callable, symbol: str, reflected: bool = False):
    def method(self: Fn, other: Any) -> Any:
        if isinstance(other, (str, bytes)):
            return NotImplemented
        if callable(other):
            g = other

            def h(*a: Any, **k: Any) -> Any:
                x, y = self._f(*a, **k), g(*a, **k)
                return op(y, x) if reflected else op(x, y)

            other_label = _label(g)
        else:
            c = other

            def h(*a: Any, **k: Any) -> Any:
                x = self._f(*a, **k)
                return op(c, x) if reflected else op(x, c)

            other_label = _const(c)
        left, right = (other_label, _label(self)) if reflected else (_label(self), other_label)
        return _derive(self, h, f"{left}{symbol}{right}")

    return method


for _name, _op, _sym in [
    ("add", operator.add, " + "),
    ("sub", operator.sub, " - "),
    ("mul", operator.mul, "*"),
    ("truediv", operator.truediv, "/"),
    ("floordiv", operator.floordiv, "//"),
    ("mod", operator.mod, " % "),
    ("pow", operator.pow, "**"),
]:
    setattr(Fn, f"__{_name}__", _binary(_op, _sym))
    setattr(Fn, f"__r{_name}__", _binary(_op, _sym, reflected=True))


def fn(f: Callable) -> Fn:
    """Make ``f`` a function you can do math with: ``f**2``, ``2*f + g``, ``threo.sin(f)``,
    ``f @ g`` (composition). Use it as a decorator (``@threo.fn``). In 3odesic, top-level
    functions get this automatically."""
    if isinstance(f, Fn):
        return f
    if not callable(f):
        raise TypeError(f"fn() needs a function, not {type(f).__name__}")
    return Fn(f)


def is_plain_function(v: Any, filename: str | None = None) -> bool:
    """A def or lambda (optionally: one whose code came from ``filename``)."""
    if not isinstance(v, types.FunctionType):
        return False
    return filename is None or v.__code__.co_filename == filename
