"""Observable objects: anything whose mutation should re-render the graph and, inside 3odesic,
re-run the cells that depend on it."""

from __future__ import annotations

from ._runtime import RT


class Observable:
    """Mixin with a version counter.

    Every mutation calls :meth:`_changed`, which bumps ``_version`` (so the scene knows to
    re-serialize anything plotted from this object) and tells the runtime about it.
    """

    _version: int = 0

    def _changed(self) -> None:
        self._version = self._version + 1
        RT.notify_changed(self)
