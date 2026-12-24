"""The scene: every plotted object, serialized to the 3odesic scene protocol.

The protocol is language-agnostic (see ``protocol/PROTOCOL.md`` in the 3odesic repo). Each
object is ``{"id", "kind", "owner", "z", "style", "data"}``; numeric arrays stay numpy arrays
here and are encoded by :mod:`threo._encode` for transport.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

from ._runtime import RT
from ._sampling import SampleErrors
from .observable import Observable

PROTOCOL_VERSION = 1
_serial = itertools.count(1)

STYLE_KEYS = ("color", "opacity", "size", "width", "line", "fill", "label", "hidden", "drag")


class Plot(Observable):
    """Handle returned by :func:`threo.plot`. Change its style and the graph updates::

        h = threo.plot(P)
        h.color = "orange"
        h.hidden = True
    """

    def __init__(self, source: Any, kind: str, style: dict, serialize: Callable[[Plot], dict],
                 viewport_dependent: bool = False):
        self.id, self.owner, self.z = RT.next_plot_id()
        self.serial = next(_serial)
        self.source = source
        self.kind = kind
        self._style = {k: v for k, v in style.items() if v is not None}
        self._serialize = serialize
        self.viewport_dependent = viewport_dependent
        self.errors = SampleErrors()

    # style properties -------------------------------------------------------------------
    def _get(self, key: str) -> Any:
        return self._style.get(key)

    def _put(self, key: str, value: Any) -> None:
        if key == "color":
            from .style import resolve

            value = resolve(value, 0)
        if key == "drag" and value is False:
            value = None
        if value is None:
            self._style.pop(key, None)
        else:
            self._style[key] = value
        self._changed()

    color = property(lambda s: s._get("color"), lambda s, v: s._put("color", v))
    opacity = property(lambda s: s._get("opacity"), lambda s, v: s._put("opacity", v))
    size = property(lambda s: s._get("size"), lambda s, v: s._put("size", v))
    width = property(lambda s: s._get("width"), lambda s, v: s._put("width", v))
    line = property(lambda s: s._get("line"), lambda s, v: s._put("line", v))
    fill = property(lambda s: s._get("fill"), lambda s, v: s._put("fill", v))
    label = property(lambda s: s._get("label"), lambda s, v: s._put("label", v))
    hidden = property(lambda s: bool(s._get("hidden")), lambda s, v: s._put("hidden", bool(v) or None))
    drag = property(lambda s: s._get("drag"), lambda s, v: s._put("drag", v))

    @property
    def draggable(self) -> bool:
        return self.kind == "points" and bool(self._style.get("drag"))

    def remove(self) -> None:
        RT.scene.remove(self.id)

    def source_version(self) -> int:
        src = self.source
        return getattr(src, "_version", 0) if isinstance(src, Observable) else 0

    def key(self) -> tuple:
        """Changes whenever the serialized object would. A cell that re-runs makes a new plot,
        which is normally re-serialized; a source whose drawing depends only on its own state
        (a network) is compared by identity and version instead, so re-running a cell that
        plots it is free (the source is kept in the key, so its id can't be reused)."""
        vp = RT.viewport_version if self.viewport_dependent else 0
        src = self.source
        if getattr(src, "_stable_plot", False):
            style = tuple(sorted((k, repr(v)) for k, v in self._style.items()))
            return (src, self.kind, style, self.source_version(), vp)
        return (self.serial, self._version, self.source_version(), vp)

    def to_protocol(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "owner": self.owner,
            "z": self.z,
            "style": dict(self._style),
            "data": self._serialize(self),
        }

    def __repr__(self) -> str:
        return f"<plot {self.kind} {self.id}>"


class Scene:
    def __init__(self) -> None:
        self.plots: dict[str, Plot] = {}
        self.emitted: dict[str, tuple] = {}
        self.emitted_settings_version = 0

    def add(self, plot: Plot) -> Plot:
        self.plots[plot.id] = plot
        return plot

    def get(self, pid: str) -> Plot | None:
        return self.plots.get(pid)

    def remove(self, pid: str) -> None:
        self.plots.pop(pid, None)

    def remove_owner(self, owner: str) -> None:
        for pid in [p for p, h in self.plots.items() if h.owner == owner]:
            del self.plots[pid]

    def owned_by(self, owner: str) -> list[Plot]:
        return [h for h in self.plots.values() if h.owner == owner]

    def clear(self) -> None:
        self.plots.clear()

    def has_unshown(self) -> bool:
        return bool(self.plots)

    def flush(self) -> list[dict]:
        """Ops (upsert / remove / settings) describing what changed since the last flush."""
        ops: list[dict] = []
        for pid, h in list(self.plots.items()):
            key = h.key()
            if self.emitted.get(pid) == key:
                continue
            obj = _safe_protocol(h)
            if obj is None:
                continue
            ops.append({"op": "upsert", "obj": obj})
            self.emitted[pid] = key
        for pid in [p for p in self.emitted if p not in self.plots]:
            ops.append({"op": "remove", "id": pid})
            del self.emitted[pid]
        if RT.settings_version != self.emitted_settings_version:
            ops.append({"op": "settings", "settings": dict(RT.settings)})
            self.emitted_settings_version = RT.settings_version
        return ops

    def reset_emitted(self) -> None:
        self.emitted.clear()
        self.emitted_settings_version = 0

    def snapshot(self) -> dict:
        """Full scene (for a static renderer), sampled over a generous area."""
        prev = RT.static
        RT.static = True
        try:
            objs = [o for o in (_safe_protocol(h) for h in self.plots.values()) if o is not None]
        finally:
            RT.static = prev
        return {"version": PROTOCOL_VERSION, "objects": objs, "settings": dict(RT.settings)}


def _safe_protocol(h: Plot) -> dict | None:
    try:
        return h.to_protocol()
    except KeyboardInterrupt:
        raise
    except Exception as e:  # noqa: BLE001 - user functions can fail while sampling
        h.errors.note(e)
        return None
