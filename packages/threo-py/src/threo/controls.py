"""Reactive values and widgets: ``state``, ``slider`` and ``button``.

A :class:`State` is a box holding a value. Changing ``s.value`` (from a loop, a button, an event
handler…) redraws the graph and, inside 3odesic, re-runs the cells that use ``s``. States act
like their value in arithmetic, so ``a = threo.slider(0, 10)`` can be used as ``a * x``.
"""

from __future__ import annotations

import math
import operator
from collections.abc import Callable
from typing import Any

import numpy as np

from ._runtime import RT
from ._util import fmt_num
from .observable import Observable


class State(Observable):
    """A reactive value made by :func:`threo.state`; read and set ``.value``."""

    def __init__(self, value: Any = None):
        self._value = value

    @property
    def value(self) -> Any:
        return self._value

    @value.setter
    def value(self, v: Any) -> None:
        self._value = v
        self._changed()

    def set(self, v: Any) -> State:
        self.value = v
        return self

    def _threo_value(self) -> Any:
        return self._value

    def __array__(self, dtype=None, copy=None):
        return np.asarray(self._value, dtype=dtype)

    def __float__(self) -> float:
        return float(self._value)

    def __int__(self) -> int:
        return int(self._value)

    def __index__(self) -> int:
        return operator.index(self._value)

    def __bool__(self) -> bool:
        return bool(self._value)

    def __round__(self, n=None):
        return round(self._value, n)

    def __format__(self, spec: str) -> str:
        return format(self._value, spec)

    def __repr__(self) -> str:
        return f"state({self._value!r})"

    def __eq__(self, other: object) -> bool:
        return self._value == _unwrap(other)

    def __lt__(self, other):
        return self._value < _unwrap(other)

    def __le__(self, other):
        return self._value <= _unwrap(other)

    def __gt__(self, other):
        return self._value > _unwrap(other)

    def __ge__(self, other):
        return self._value >= _unwrap(other)

    __hash__ = None  # type: ignore[assignment]


def _unwrap(v: Any) -> Any:
    return v._value if isinstance(v, State) else v


def _binop(op):
    def f(self, other):
        return op(self._value, _unwrap(other))

    def r(self, other):
        return op(_unwrap(other), self._value)

    return f, r


for _name, _op in {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "truediv": operator.truediv,
    "floordiv": operator.floordiv,
    "mod": operator.mod,
    "pow": operator.pow,
    "matmul": operator.matmul,
}.items():
    _f, _r = _binop(_op)
    setattr(State, f"__{_name}__", _f)
    setattr(State, f"__r{_name}__", _r)

State.__neg__ = lambda self: -self._value  # type: ignore[attr-defined]
State.__pos__ = lambda self: +self._value  # type: ignore[attr-defined]
State.__abs__ = lambda self: abs(self._value)  # type: ignore[attr-defined]


def state(value: Any = None) -> State:
    """A reactive value. Change it with ``s.value = …`` and everything using it updates."""
    return State(value)


class Widget:
    kind = "widget"

    def _register(self, label: str | None) -> None:
        self.id, self.owner = RT.next_widget_id()
        self.label = label
        k = RT.kernel
        if k is not None:
            k.register_widget(self)

    def describe(self) -> dict:  # pragma: no cover - abstract
        raise NotImplementedError


class Slider(State, Widget):
    """A slider made by :func:`threo.slider`. Acts like the number it is set to."""

    kind = "slider"

    def __init__(self, min: float = 0, max: float = 10, step: float | None = None,
                 value: float | None = None, label: str | None = None):
        if max <= min:
            raise ValueError("slider: max must be greater than min")
        self.min, self.max = float(min), float(max)
        self.step = float(step) if step else None
        self._register(label)
        start = float(value) if value is not None else self.min
        remembered = RT.widget_values.get(self.id)
        if remembered is not None:
            start = remembered
        State.__init__(self, self._clamp(start))

    def _clamp(self, v: float) -> float:
        v = min(self.max, max(self.min, float(v)))
        if self.step:
            v = self.min + round((v - self.min) / self.step) * self.step
            v = float(f"{v:.12g}")
        return v

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, v: float) -> None:
        self._value = self._clamp(v)
        RT.widget_values[self.id] = self._value
        self._changed()

    def describe(self) -> dict:
        return {
            "id": self.id,
            "kind": "slider",
            "label": self.label,
            "min": self.min,
            "max": self.max,
            "step": self.step,
            "value": self._value,
        }

    def __repr__(self) -> str:
        return f"slider({fmt_num(self._value)} in [{fmt_num(self.min)}, {fmt_num(self.max)}])"


def slider(min: float = 0, max: float = 10, step: float | None = None, value: float | None = None,
           *, label: str | None = None) -> Slider:
    """A slider widget, shown under its cell. Acts like a number in arithmetic.

    Moving the slider re-runs the cells that use it. The position you choose is remembered when
    the cell itself re-runs.
    """
    return Slider(min, max, step, value, label)


class Button(Widget):
    """A button made by :func:`threo.button`."""

    kind = "button"

    def __init__(self, label: str, fn: Callable[[], Any]):
        self.fn = fn
        self.clicks = 0
        self._register(label)

    def click(self) -> Any:
        self.clicks += 1
        return self.fn()

    def describe(self) -> dict:
        return {"id": self.id, "kind": "button", "label": self.label}

    def __repr__(self) -> str:
        return f"button({self.label!r})"


def button(label: str, fn: Callable[[], Any] | None = None):
    """A button shown under its cell; clicking it calls ``fn``. Usable as a decorator::

        @threo.button("Reset")
        def reset():
            P.set(start)
    """
    if fn is None:
        def deco(f):
            Button(label, f)
            return f

        return deco
    return Button(label, fn)


def _is_finite_number(v: Any) -> bool:
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False
