"""Inline display in Jupyter: the standalone page inside a sandboxed iframe."""

from __future__ import annotations

import html

from .._runtime import RT


def scene_iframe(height: int = 460) -> str:
    from .html import render_html

    doc = render_html()
    return (
        f'<iframe srcdoc="{html.escape(doc, quote=True)}" '
        f'style="width:100%;height:{int(height)}px;border:1px solid #ddd;border-radius:6px" '
        'sandbox="allow-scripts"></iframe>'
    )


def display_scene(height: int = 460) -> None:
    from IPython.display import HTML, display

    display(HTML(scene_iframe(height)))
    RT.shown = True
