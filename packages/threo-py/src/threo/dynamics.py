"""Animation and events without a ticker.

    @threo.loop(fps=60)
    def step(dt):
        ball.x += vx * dt          # ball is a threo.point: the graph follows

    @threo.loop(fps=4, autoplay=False)
    def kmeans():                  # starts paused: press play, or step one frame at a time
        ...
        return moved > 0           # returning False stops the loop

    for i in range(len(P)):        # top-level await works in 3odesic cells
        P[i] = (P[i].x, 0)
        await threo.frame()

    @threo.on_drag(P)
    def snapped(i, x, y):
        P[i] = (round(x), round(y))

Loops and handlers belong to the cell that defines them: editing or deleting the cell stops them.
In a plain local script there is no live graph to animate, so loops are not run.
"""

from __future__ import annotations

import asyncio
import inspect
import warnings
from collections.abc import Callable
from typing import Any

from ._runtime import RT, current


class Loop:
    def __init__(self, fn: Callable, fps: float, autoplay: bool = True):
        self.fn = fn
        self.fps = max(1.0, min(240.0, float(fps)))
        self.wants_dt = _arity(fn) >= 1
        ctx = current()
        self.owner = ctx.cell_id if ctx else None
        self.running = bool(autoplay)
        self.autoplay = bool(autoplay)
        #: how many times the function has been called
        self.frame = 0
        #: the function returned False (it said it is done)
        self.finished = False
        self.id = None
        #: objects only this loop changes (threo.nn.fit's network): set, and the cell re-runs
        #: when anything else it reads changes, instead of never
        self.follows: tuple | None = None

    def play(self) -> None:
        self.running, self.finished = True, False

    def pause(self) -> None:
        self.running = False

    def __repr__(self) -> str:
        return f"loop({getattr(self.fn, '__name__', 'fn')}, fps={self.fps:g}, frame={self.frame})"


def loop(fn: Callable | None = None, *, fps: float = 60, autoplay: bool = True):
    """Decorator: call ``fn(dt)`` (or ``fn()``) about ``fps`` times a second.

    The cell gets play/pause, step and reset controls. ``autoplay=False`` starts paused, which
    suits algorithms you want to step through. Return ``False`` from ``fn`` to stop, e.g. once
    an algorithm has converged. Reset re-runs the cells this one depends on, which puts
    everything back the way it started (random numbers included, since they are stable).
    """

    def deco(f: Callable):
        lp = Loop(f, fps, autoplay)
        k = RT.kernel
        if k is not None:
            k.register_loop(lp)
        else:
            warnings.warn(
                "threo.loop only animates inside 3odesic; in a local script it is not run",
                stacklevel=2,
            )
        f.loop = lp  # type: ignore[attr-defined]
        return f

    return deco(fn) if fn is not None else deco


async def frame() -> None:
    """Redraw now and wait for the next animation frame (about 1/60 s)."""
    k = RT.kernel
    if k is not None:
        await k.frame(None)
    else:
        await asyncio.sleep(1 / 60)


async def sleep(seconds: float) -> None:
    """Redraw now and wait ``seconds``."""
    k = RT.kernel
    if k is not None:
        await k.frame(float(seconds))
    else:
        await asyncio.sleep(float(seconds))


def on_drag(target: Any):
    """Decorator: call ``fn(index, x, y)`` after a point of ``target`` is dragged."""

    def deco(f: Callable):
        k = RT.kernel
        if k is not None:
            k.register_handler("drag", f, target)
        return f

    return deco


def on_click(fn: Callable):
    """Decorator: call ``fn(x, y)`` when empty graph space is clicked."""
    k = RT.kernel
    if k is not None:
        k.register_handler("click", fn, None)
    return fn


# what people call keys, from what browsers call them ("ArrowLeft", " ")
_KEY_NAMES = {"arrowleft": "left", "arrowright": "right", "arrowup": "up", "arrowdown": "down",
              "spacebar": "space", "esc": "escape", "return": "enter", "del": "delete"}


def key_name(key: Any) -> str:
    """A key's name as threo uses it: "left", "space", "a" (letters in lower case)."""
    k = str(key)
    if k == " ":
        return "space"
    low = k.strip().lower()
    return _KEY_NAMES.get(low, low)


def on_key(key: Any = None):
    """Decorator: call ``fn`` when a key is pressed while the graph has focus (click it first).

    ``@threo.on_key("space")`` calls ``fn()`` for the space bar, and a bare ``@threo.on_key``
    calls ``fn(key)`` for every key, with names like ``"left"``, ``"up"``, ``"space"``,
    ``"enter"`` and ``"a"``. For keys held down, use ``threo.keydown`` in a loop.
    """
    def register(fn: Callable, name: str | None) -> Callable:
        k = RT.kernel
        if k is not None:
            k.register_handler("key", fn, name)
        return fn

    if callable(key):  # @threo.on_key with no key: every key
        return register(key, None)
    name = None if key is None else key_name(key)
    return lambda fn: register(fn, name)


def keydown(key: Any) -> bool:
    """Whether ``key`` is held down right now (while the graph has focus), for games in a loop::

        @threo.loop
        def move(dt):
            if threo.keydown("left"):
                ship.x -= 5 * dt
    """
    return key_name(key) in RT.keys


def _arity(fn: Callable) -> int:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return 0
    n = 0
    for p in sig.parameters.values():
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty:
            n += 1
        elif p.kind == p.VAR_POSITIONAL:
            return 99
    return n
