"""Standalone HTML: the 3odesic renderer (bundled with threo) plus the scene, in one file."""

from __future__ import annotations

import html
import json
import os
import tempfile
import time
import webbrowser
from importlib import resources

from .._encode import to_jsonable
from .._runtime import RT

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>html,body{{margin:0;height:100%;background:#fff;font-family:system-ui,-apple-system,sans-serif}}
#threo-graph{{position:fixed;inset:0}}
#threo-note{{position:fixed;left:10px;bottom:8px;font-size:12px;color:#888;pointer-events:none}}</style>
</head>
<body>
<div id="threo-graph"></div>
<div id="threo-note">threo · static graph (open in 3odesic for live Python)</div>
<script>{renderer}</script>
<script>ThreoRenderer.mountStatic(document.getElementById("threo-graph"), {scene});</script>
</body>
</html>
"""


def renderer_js() -> str:
    try:
        return resources.files("threo").joinpath("_static/renderer.js").read_text(encoding="utf-8")
    except FileNotFoundError as e:  # pragma: no cover - only in a broken checkout
        raise RuntimeError(
            "threo's bundled renderer is missing; run `pnpm --filter @3odesic/renderer build`"
        ) from e


def render_html(title: str = "threo graph") -> str:
    from ..plotting import scene

    snap = to_jsonable(scene())
    scene_js = json.dumps(snap, separators=(",", ":")).replace("</", "<\\/")
    renderer = renderer_js().replace("</script", "<\\/script")
    return _TEMPLATE.format(title=html.escape(title), renderer=renderer, scene=scene_js)


def write_and_open(path: str | None = None, open_browser: bool = True) -> str:
    doc = render_html()
    if path is None:
        fd, path = tempfile.mkstemp(prefix=f"threo-{int(time.time())}-", suffix=".html")
        os.close(fd)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    RT.shown = True
    if open_browser:
        webbrowser.open("file://" + os.path.abspath(path))
    return path
