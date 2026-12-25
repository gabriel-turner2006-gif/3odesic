"""Colours."""

from __future__ import annotations

import colorsys
import difflib
import re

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


# every colour name a browser knows (threo's own names above take precedence)
CSS_NAMES = frozenset("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown
burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan
darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro
ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow
lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray
lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise
mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab
orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru
pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown
seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan
teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen transparent
""".split())

_HEX = re.compile(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
_FUNCTION = re.compile(r"(?:rgba?|hsla?)\(\s*[-+.\d%\s,/a-z]*\)", re.IGNORECASE)


def resolve(color: str | None, index: int) -> str:
    if color is None:
        return COLORS[index % len(COLORS)]
    if not isinstance(color, str):
        raise TypeError(f"a colour is a string like \"blue\" or \"#2f6fbf\", not {type(color).__name__}")
    c = color.strip()
    low = c.lower().replace(" ", "")
    if low in NAMED:
        return NAMED[low]
    if low in CSS_NAMES:
        return low  # "Light Blue" is the browser's "lightblue"
    if _HEX.fullmatch(c) or _FUNCTION.fullmatch(c):
        return c
    close = difflib.get_close_matches(low, sorted(set(NAMED) | CSS_NAMES), n=2, cutoff=0.6)
    hint = f" Did you mean {' or '.join(repr(m) for m in close)}?" if close else ""
    raise ValueError(f"{color!r} isn't a colour.{hint} Use a name like \"blue\", a hex code like \"#2f6fbf\", "
                     "or threo.rgb(r, g, b).")
