"""Colours."""

from __future__ import annotations

import colorsys

# 3odesic's default colour cycle
COLORS = ["#d1473f", "#2f6fbf", "#3a8f4a", "#6b4bb0", "#f08a24", "#262626"]

NAMED = {
    "red": "#d1473f",
    "blue": "#2f6fbf",
    "green": "#3a8f4a",
    "purple": "#6b4bb0",
    "orange": "#f08a24",
    "black": "#262626",
    "gray": "#8a8a8a",
    "grey": "#8a8a8a",
    "white": "#ffffff",
    "pink": "#e0559b",
    "teal": "#1f9a8f",
    "yellow": "#e8c21a",
    "brown": "#8b5a2b",
}


def rgb(r: float, g: float, b: float) -> str:
    """A colour from red, green, blue components in 0–255."""
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in (r, g, b)))


def hsv(h: float, s: float, v: float) -> str:
    """A colour from hue (degrees, 0–360), saturation and value (0–1)."""
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360, max(0, min(1, s)), max(0, min(1, v)))
    return rgb(r * 255, g * 255, b * 255)


def resolve(color: str | None, index: int) -> str:
    if color is None:
        return COLORS[index % len(COLORS)]
    c = str(color).strip()
    return NAMED.get(c.lower(), c)
