#!/usr/bin/env python3
"""The 3odesic logo: a sphere with a geodesic triangle cut out of it.

On a sphere the straightest possible lines, the geodesics, are great circles.
Each edge of the triangle is an arc of one, which is why its corners add up to
more than 180 degrees (here 3 x 81.5 = 244.5).

Seen straight on (orthographic projection), every great circle is an ellipse
centred on the disc whose long radius is the sphere's radius. So each edge is
exactly one SVG elliptical arc, and the mark is a single path: the disc, with
the triangle cut out by the even-odd fill rule.

    python3 brand/mark.py    # rewrites the SVG files next to this script

Standard library only. The wordmark is "3odesic" set in Outfit SemiBold
(SIL Open Font License), kerned and outlined, so no font is needed to draw it.
"""

import math
import re
from pathlib import Path

RED = "#E5463C"
INK = "#1D1D1F"
NAVY = "#1F2A44"
WHITE = "#FFFFFF"

# The triangle: equilateral, its centre moved up and to the left of the
# sphere's centre, with its corners pointing up, down-left and down-right.
SIDE = 80.0  # length of each side, in degrees of arc
SHIFT = 0.24  # distance of its centre from the disc's centre, as a fraction of the radius
TOWARD = 135.0  # direction of that shift, degrees counter-clockwise from +x (135 = up-left)
TURN = 75.0  # direction of the first corner from the triangle's centre, degrees from +x


def _unit(v):
    s = math.sqrt(sum(c * c for c in v))
    return tuple(c / s for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _n(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def triangle(side=SIDE, shift=SHIFT, toward=TOWARD, turn=TURN):
    """The three corners as unit vectors: x right, y up, z toward the viewer."""
    t = math.radians(toward)
    cx, cy = shift * math.cos(t), shift * math.sin(t)
    c = (cx, cy, math.sqrt(1 - cx * cx - cy * cy))
    # distance from the centre of an equilateral spherical triangle to its corners
    rho = math.acos(math.sqrt((2 * math.cos(math.radians(side)) + 1) / 3))
    right = _unit(_cross((0.0, 1.0, 0.0), c))
    up = _cross(c, right)
    corners = []
    for k in range(3):
        a = math.radians(turn) + 2 * math.pi * k / 3
        corners.append(_unit(tuple(
            math.cos(rho) * c[i] + math.sin(rho) * (math.cos(a) * right[i] + math.sin(a) * up[i])
            for i in range(3)
        )))
    return corners


def corner_angle():
    """Each interior angle of the triangle, in degrees."""
    a, b, c = triangle()
    n1, n2 = _unit(_cross(a, b)), _unit(_cross(a, c))
    return math.degrees(math.acos(sum(x * y for x, y in zip(n1, n2))))


def mark_path(cx, cy, r):
    """Path data for the mark: a disc of radius r centred at (cx, cy), with the
    triangle cut out. Fill it with fill-rule="evenodd"."""
    corners = triangle()

    def at(v):
        return cx + r * v[0], cy - r * v[1]

    half = f"A{_n(r)} {_n(r)} 0 1 1"
    d = [f"M{_n(cx - r)} {_n(cy)}{half} {_n(cx + r)} {_n(cy)}{half} {_n(cx - r)} {_n(cy)}Z"]
    x, y = at(corners[0])
    d.append(f"M{_n(x)} {_n(y)}")
    for i in range(3):
        p, q = corners[i], corners[(i + 1) % 3]
        n = _unit(_cross(p, q))  # the pole of this edge's great circle
        # The circle's shadow: long radius r across the direction of n's shadow,
        # short radius r * |n_z|. SVG measures the tilt clockwise (y points down).
        tilt = math.degrees(math.atan2(-n[0], -n[1]))
        sweep = 1 if p[0] * q[1] - p[1] * q[0] < 0 else 0
        x, y = at(q)
        d.append(f"A{_n(r)} {_n(r * abs(n[2]))} {_n(tilt)} 0 {sweep} {_n(x)} {_n(y)}")
    d.append("Z")
    return "".join(d)


# The wordmark: each letter's outline from Outfit SemiBold, already kerned.
# Generated data; the long lines are intentional.
UPM = 1000
CAP = 703
# (letter, x position, outline with y up, ink bounds xmin ymin xmax ymax), all in font units
GLYPHS = [
    ('3', 0, 'M249 -10Q178 -10 119.0 15.5Q60 41 20 89L110 178Q130 148 167.0 130.0Q204 112 247 112Q287 112 316.0 126.5Q345 141 361.5 167.5Q378 194 378 229Q378 266 361.5 292.0Q345 318 314.0 332.0Q283 346 240 346Q221 346 201.0 343.5Q181 341 167 336L227 412Q252 420 276.5 425.5Q301 431 322 431Q376 431 419.5 405.5Q463 380 488.5 333.5Q514 287 514 224Q514 154 481.0 101.5Q448 49 388.5 19.5Q329 -10 249 -10ZM167 336V414L347 623L503 625L317 412ZM59 585V703H503V625L392 585Z', (20, -10, 514, 703)),
    ('o', 540, 'M285 -10Q212 -10 153.5 23.5Q95 57 60.5 114.5Q26 172 26 243Q26 314 60.0 370.5Q94 427 153.0 460.5Q212 494 284 494Q358 494 416.5 460.5Q475 427 509.0 370.5Q543 314 543 243Q543 172 509.0 114.5Q475 57 416.5 23.5Q358 -10 285 -10ZM284 112Q321 112 349.5 128.5Q378 145 393.5 174.5Q409 204 409 242Q409 280 393.0 309.0Q377 338 349.0 354.5Q321 371 284 371Q248 371 220.0 354.5Q192 338 176.0 309.0Q160 280 160 242Q160 204 176.0 174.5Q192 145 220.0 128.5Q248 112 284 112Z', (26, -10, 543, 494)),
    ('d', 1099, 'M262 -10Q195 -10 142.0 23.0Q89 56 58.5 113.0Q28 170 28 241Q28 313 58.5 370.0Q89 427 141.5 460.0Q194 493 262 493Q314 493 355.5 472.0Q397 451 422.5 413.5Q448 376 450 329V157Q448 110 423.0 72.0Q398 34 356.0 12.0Q314 -10 262 -10ZM284 111Q321 111 348.5 127.5Q376 144 391.5 173.5Q407 203 407 242Q407 280 391.5 309.5Q376 339 348.5 355.5Q321 372 285 372Q248 372 220.5 355.0Q193 338 177.5 309.0Q162 280 162 242Q162 203 177.5 173.5Q193 144 221.0 127.5Q249 111 284 111ZM530 0H400V130L421 248L399 364V723H530Z', (28, -10, 530, 723)),
    ('e', 1677, 'M289 -10Q213 -10 154.0 22.5Q95 55 60.5 112.0Q26 169 26 242Q26 314 59.5 370.5Q93 427 151.0 460.5Q209 494 280 494Q350 494 403.5 462.5Q457 431 487.5 376.5Q518 322 518 253Q518 240 516.5 226.5Q515 213 511 196L105 195V293L450 294L397 253Q395 296 381.5 325.0Q368 354 342.5 369.5Q317 385 280 385Q241 385 212.0 367.5Q183 350 167.5 318.5Q152 287 152 244Q152 200 168.5 167.5Q185 135 216.0 117.5Q247 100 288 100Q325 100 355.0 112.5Q385 125 407 150L484 73Q449 32 398.5 11.0Q348 -10 289 -10Z', (26, -10, 518, 494)),
    ('s', 2208, 'M224 -11Q183 -11 143.5 0.0Q104 11 71.0 30.5Q38 50 14 78L92 157Q117 129 150.0 115.0Q183 101 223 101Q255 101 271.5 110.0Q288 119 288 137Q288 157 270.5 168.0Q253 179 225.0 186.5Q197 194 166.5 203.5Q136 213 108.0 228.5Q80 244 62.5 271.5Q45 299 45 343Q45 389 67.5 423.0Q90 457 132.0 476.0Q174 495 231 495Q291 495 339.5 474.0Q388 453 420 411L341 332Q319 359 291.5 371.0Q264 383 232 383Q203 383 187.5 374.0Q172 365 172 349Q172 331 189.5 321.0Q207 311 235.0 303.5Q263 296 293.5 286.5Q324 277 351.5 260.0Q379 243 396.5 215.0Q414 187 414 143Q414 72 363.0 30.5Q312 -11 224 -11Z', (14, -11, 420, 495)),
    ('i', 2642, 'M58 0V483H190V0ZM124 561Q92 561 71.0 582.5Q50 604 50 636Q50 667 71.0 689.0Q92 711 124 711Q157 711 177.5 689.0Q198 667 198 636Q198 604 177.5 582.5Q157 561 124 561Z', (50, 0, 198, 711)),
    ('c', 2880, 'M286 -10Q212 -10 153.0 23.0Q94 56 60.0 113.0Q26 170 26 241Q26 313 60.0 370.0Q94 427 153.5 460.5Q213 494 286 494Q343 494 391.0 473.0Q439 452 474 413L390 328Q371 349 344.5 360.0Q318 371 286 371Q250 371 221.5 354.5Q193 338 176.5 309.5Q160 281 160 242Q160 204 176.5 174.5Q193 145 221.5 128.5Q250 112 286 112Q319 112 345.5 123.5Q372 135 391 157L476 72Q439 32 391.0 11.0Q343 -10 286 -10Z', (26, -10, 476, 494)),
]


def _place(d, x0, y0, s):
    """Outline d (font units, y up) scaled by s with its origin moved to (x0, y0), y down."""
    out, cmd, axis, prev_num = [], "", 0, False
    for t in re.findall(r"[A-Za-z]|-?\d*\.?\d+", d):
        if t.isalpha():
            cmd, axis, prev_num = t, 0, False
            out.append(t)
            continue
        v = float(t)
        if cmd == "H" or (cmd != "V" and axis == 0):
            w = _n(x0 + s * v)
        else:
            w = _n(y0 - s * v)
        if cmd not in "HV":
            axis ^= 1
        out.append((" " if prev_num and not w.startswith("-") else "") + w)
        prev_num = True
    return "".join(out)


def _glyphs(x0, baseline, s, skip=""):
    return "".join(_place(d, x0 + s * gx, baseline, s) for ch, gx, d, _ in GLYPHS if ch not in skip)


def lockup(text, mark=RED):
    """The mark, then the word. Returns (body, width, height); the mark is 100 tall."""
    D = 100.0
    s = D / (1.45 * CAP)  # the mark is 1.45 times the height of the capitals
    baseline = D / 2 + CAP * s / 2  # the word's capitals are centred on the mark
    first, last = GLYPHS[0], GLYPHS[-1]
    x0 = D * 1.3 - first[3][0] * s  # gap: 0.3 of the mark's width
    width = x0 + (last[1] + last[3][2]) * s
    body = (f'<path fill="{mark}" fill-rule="evenodd" d="{mark_path(D / 2, D / 2, D / 2)}"/>'
            f'<path fill="{text}" d="{_glyphs(x0, baseline, s)}"/>')
    return body, width, D


def wordmark(text, mark=RED):
    """'3odesic' with the sphere as its o. Returns (body, width, height); capitals are 100 tall."""
    s = 100.0 / CAP
    o = next(g for g in GLYPHS if g[0] == "o")
    ox0, oy0, ox1, oy1 = o[3]
    r = (oy1 - oy0) / 2 * 1.08 * s  # a touch larger than the o it replaces
    cx = (o[1] + (ox0 + ox1) / 2) * s
    top = max(max(g[3][3] for g in GLYPHS) * s, (oy0 + oy1) / 2 * s + r)
    bottom = min(min(g[3][1] for g in GLYPHS) * s, (oy0 + oy1) / 2 * s - r)
    left = GLYPHS[0][3][0] * s
    right = (GLYPHS[-1][1] + GLYPHS[-1][3][2]) * s
    baseline = top
    cy = baseline - (oy0 + oy1) / 2 * s
    body = (f'<path fill="{text}" d="{_glyphs(-left, baseline, s, skip="o")}"/>'
            f'<path fill="{mark}" fill-rule="evenodd" d="{mark_path(cx - left, cy, r)}"/>')
    return body, right - left, top - bottom


def _svg(body, w, h):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(w)} {_n(h)}" role="img">'
            f"<title>3odesic</title>{body}</svg>\n")


def _mark(fill):
    return _svg(f'<path fill="{fill}" fill-rule="evenodd" d="{mark_path(50, 50, 50)}"/>', 100, 100)


def _icon(bg, radius, size):
    """A 512 app icon: the mark, `size` of the width across, on a square `radius` round."""
    r = 512 * size / 2
    return _svg(f'<rect width="512" height="512" rx="{_n(radius)}" fill="{bg}"/>'
                f'<path fill="{RED}" fill-rule="evenodd" d="{mark_path(256, 256, r)}"/>', 512, 512)


FILES = {
    "mark.svg": lambda: _mark(RED),
    "mark-ink.svg": lambda: _mark(INK),
    "mark-white.svg": lambda: _mark(WHITE),
    "logo.svg": lambda: _svg(*lockup(INK)),
    "logo-white.svg": lambda: _svg(*lockup(WHITE)),
    "wordmark.svg": lambda: _svg(*wordmark(INK)),
    "wordmark-white.svg": lambda: _svg(*wordmark(WHITE)),
    "icon.svg": lambda: _icon(NAVY, 112, 0.66),
    "icon-light.svg": lambda: _icon(WHITE, 112, 0.66),
    # full bleed, with the mark inside the central 80% circle that platforms never crop
    "icon-maskable.svg": lambda: _icon(NAVY, 0, 0.56),
}


def main():
    here = Path(__file__).resolve().parent
    for name, make in FILES.items():
        (here / name).write_text(make())
    print(f"wrote {len(FILES)} files to {here}; corner angle {corner_angle():.1f} degrees")


if __name__ == "__main__":
    main()
