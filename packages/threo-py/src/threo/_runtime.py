"""Shared runtime state for threo.

threo runs in two worlds:

* **Locally** (a script, a REPL, Jupyter): plots accumulate in a global scene and are shown
  with the bundled renderer.
* **Inside 3odesic**, where a :class:`threo.kernel.Kernel` drives execution cell by cell. The
  kernel attaches itself here (``RT.kernel``) and sets a :class:`CellContext` while each cell
  (or a callback owned by a cell) runs, so plots, widgets and random draws know which cell
  they belong to.
"""

from __future__ import annotations

import secrets
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NamedTuple

import numpy as np

if TYPE_CHECKING:  # pragma: no cover
    from .scene import Scene


class Viewport(NamedTuple):
    xmin: float
    xmax: float
    ymin: float
    ymax: float


@dataclass
class CellContext:
    """Who is running right now. One per cell execution (or per callback invocation)."""

    cell_id: str
    index: int = 0
    in_run: bool = True  # True while the cell body itself runs (synchronously)
    rng_counter: int = 0
    plot_counter: int = 0
    color_counter: int = 0
    widget_counter: int = 0
    seed: int | None = None
    plot_prefix: str = ""


_ctx: ContextVar[CellContext | None] = ContextVar("threo_cell", default=None)


def current() -> CellContext | None:
    return _ctx.get()


def set_context(ctx: CellContext | None):
    return _ctx.set(ctx)


def reset_context(token) -> None:
    _ctx.reset(token)


@dataclass
class Runtime:
    kernel: Any = None
    viewport: Viewport = Viewport(-10.0, 10.0, -7.5, 7.5)
    pixels: tuple[int, int] = (800, 600)
    viewport_version: int = 0
    static: bool = False  # True while serializing for a static (no-Python) renderer
    changed: dict[int, Any] = field(default_factory=dict)
    global_seed: int = field(default_factory=lambda: secrets.randbits(32))
    local_rng: np.random.Generator | None = None
    local_plot_counter: int = 0
    local_color_counter: int = 0
    local_widget_counter: int = 0
    settings: dict[str, Any] = field(default_factory=dict)
    settings_version: int = 0
    widget_values: dict[str, Any] = field(default_factory=dict)
    keys: set[str] = field(default_factory=set)  # keys held down while the graph has focus
    shown: bool = False
    _scene: Scene | None = None

    @property
    def scene(self) -> Scene:
        if self._scene is None:
            from .scene import Scene

            self._scene = Scene()
        return self._scene

    def rng(self) -> np.random.Generator:
        if self.local_rng is None:
            self.local_rng = np.random.default_rng(self.global_seed)
        return self.local_rng

    def notify_changed(self, obj: Any) -> None:
        """Called by every observable mutation.

        Changes made while a cell body is running only re-render. Changes made from anywhere
        else (a drag, a loop tick, a button, an async cell between frames) are collected so the
        kernel can re-run the cells that depend on the mutated object.
        """
        if self.kernel is None:
            return
        ctx = _ctx.get()
        if ctx is not None and ctx.in_run:
            return
        self.changed[id(obj)] = obj

    def take_changed(self) -> list[Any]:
        objs = list(self.changed.values())
        self.changed.clear()
        return objs

    def set_viewport(self, xmin, xmax, ymin, ymax, width=None, height=None) -> None:
        self.viewport = Viewport(float(xmin), float(xmax), float(ymin), float(ymax))
        if width and height:
            self.pixels = (int(width), int(height))
        self.viewport_version += 1

    def set_setting(self, key: str, value: Any) -> None:
        if self.settings.get(key) != value:
            self.settings[key] = value
            self.settings_version += 1

    # --- ids & colours -------------------------------------------------------------------

    def next_plot_id(self) -> tuple[str, str | None, int]:
        """Return (plot id, owner cell id, z-order)."""
        ctx = _ctx.get()
        if ctx is None:
            self.local_plot_counter += 1
            return f"p{self.local_plot_counter}", None, self.local_plot_counter
        ctx.plot_counter += 1
        pid = f"{ctx.cell_id}:{ctx.plot_prefix}{ctx.plot_counter}"
        return pid, ctx.cell_id, ctx.index * 1000 + min(ctx.plot_counter, 999)

    def next_color_index(self) -> int:
        ctx = _ctx.get()
        if ctx is None:
            i = self.local_color_counter
            self.local_color_counter += 1
            return i
        i = ctx.index + ctx.color_counter
        ctx.color_counter += 1
        return i

    def next_widget_id(self) -> tuple[str, str | None]:
        ctx = _ctx.get()
        if ctx is None:
            self.local_widget_counter += 1
            return f"w{self.local_widget_counter}", None
        ctx.widget_counter += 1
        return f"{ctx.cell_id}:w{ctx.plot_prefix}{ctx.widget_counter}", ctx.cell_id


RT = Runtime()


def in_kernel() -> bool:
    return RT.kernel is not None
