# Outliers: a first-person shooter, drawn by threo.image.
#
# Outliers have got loose in the data: triangles, squares and hexagons that
# don't fit. Clear every one out of a level, then walk into its gold exit.
# Click the picture, then press space to start. ↑ ↓ (or W S) walk, ← → turn,
# A D step sideways, space shoots (each shot uses ink) and M shows the map.
# Green crosses mend you and blue drops are more ink. A gold star is bold
# ink: for 10 seconds your shots hit twice as hard and cost nothing. On a
# phone, play with the buttons under the last cell.
#
# Every frame is a numpy array: one ray for each column of pixels finds the
# nearest wall. Edit a level's map and the game starts again on it.
#
# Open with: threo outliers.py
import numpy as np
import threo

# %%
# The levels, one character a square. Walls: # blue-ruled paper, % green,
# & orange. E is the exit, which opens once every outlier is gone. P is you,
# facing right. Outliers: t triangle, s square, h hexagon. + mends, i is ink
# and * is bold ink.
LEVELS = {
    "Scatter plot": """
##################
#P...#......#....#
#....#..t...#..i.#
#....%......%....#
#.........t......#
#....%......%....#
###.##%%..%%##.###
#......&..&......#
#..+...&..&..s...#
#......&..&......E
#................#
##################
""",
    "Residuals": """
########################
#P.....#........#......#
#......#..t..t..#..s...#
#..##..#........#......#
#..##..%%%%..%%%%..##..#
#..........t.......##..#
####..&&&......&&&.....#
#.....&..........&..i..#
#..+..&...s......&.....#
#.....&.....*....&..t..#
#.....&&&..t...&&&.....#
#..i...................#
####%%%%..####..%%%%####
#......................#
#..t.....s.....s.....+.E
########################
""",
    "The long tail": """
##############################
#P..#.......+.#..............#
#...#..t...t..#..s.......s...#
#.i.#.........#......*.......#
#...###%%.%%###....&&&&&.....#
#.........i........&...&..t..#
#...+..............&.h.&.....#
######..########...&.+.&.....#
#....#..#......#...&&.&&.....#
#..t.#..#..s.i.#.............#
#....#..#......#######..######
#.......#..+...#....i........#
#.......####.###..h......i...#
#..s..........*............+.#
#.......t..........t.....s...E
##############################
""",
}

# %%
# The art, drawn with numpy: graph paper for the walls and floor, and the
# outliers. Every texture is T × T texels and comes in NS shades, from near
# to far, fading into the dark (FOG).
T, NS = 64, 16
FOG = np.array([18, 20, 30])
grain = np.random.default_rng(7)
ticks = np.arange(T)
fine = ticks % 8 == 0
bold = (ticks % 32 == 0) | (ticks == T - 1)


def mix(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def paper(base, rule):
    """Graph paper: a fine line every 8 texels, a bold one every 32."""
    tex = np.empty((T, T, 3))
    tex[:] = base
    tex += grain.normal(0, 5, (T, T, 1))
    tex[fine[:, None] | fine[None, :]] = mix(base, rule, 0.4)
    tex[bold[:, None] | bold[None, :]] = mix(base, rule, 0.85)
    return tex


def arrow(tex, color):
    """An arrow pointing right, for the exit."""
    y, x = np.mgrid[0:T, 0:T] + 0.5
    shaft = (abs(y - 32) < 5) & (x > 12) & (x < 38)
    head = (x >= 36) & (x < 54) & (abs(y - 32) < (54 - x) * 0.95)
    tex[shaft | head] = color
    return tex


def shades(tex, light=1.0):
    """tex lit by `light`, then faded toward FOG in NS steps."""
    k = np.linspace(0, 0.92, NS).reshape(-1, *[1] * tex.ndim)
    return (mix(tex * light, FOG, k)).clip(0, 255).astype(np.uint8)


# wall 0 is open floor; 1–3 are the papers; 4 and 5 the exit, shut and open
WALLTEX = np.stack([
    paper((0, 0, 0), (0, 0, 0)),
    paper((238, 234, 220), (70, 110, 200)),
    paper((232, 238, 222), (60, 150, 90)),
    paper((240, 232, 218), (220, 120, 50)),
    arrow(paper((150, 135, 90), (90, 80, 50)), (95, 95, 100)),
    arrow(paper((245, 205, 80), (190, 140, 30)), (30, 140, 70)),
])
NT = len(WALLTEX)
# side 0 faces east or west, side 1 north or south and is a little darker
WALL = np.stack([shades(WALLTEX), shades(WALLTEX, 0.78)]).reshape(-1, 3)
FLOOR = shades(paper((52, 58, 80), (100, 112, 150))).reshape(-1, 3)

# sprites: S × S pictures with alpha, for the outliers and things to pick up
S = 32
yy, xx = np.mgrid[0:S, 0:S] + 0.5
INK = (28, 30, 44)


def disc(x, y, r):
    return (xx - x) ** 2 + (yy - y) ** 2 < r * r


def triangle(ax, ay, bx, by, cx, cy):
    def edge(px, py, qx, qy):
        return (qx - px) * (yy - py) - (qy - py) * (xx - px)
    d = [edge(ax, ay, bx, by), edge(bx, by, cx, cy), edge(cx, cy, ax, ay)]
    return np.all([e >= 0 for e in d], axis=0) | np.all([e <= 0 for e in d], axis=0)


def stroke(x0, y0, x1, y1, w=1.3):
    """The pixels within w of a line segment."""
    t = ((xx - x0) * (x1 - x0) + (yy - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2)
    t = t.clip(0, 1)
    return (xx - x0 - t * (x1 - x0)) ** 2 + (yy - y0 - t * (y1 - y0)) ** 2 < w * w


def outline(inside):
    """The pixels of a shape that touch the outside."""
    core = inside.copy()
    for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
        core &= np.roll(inside, shift, axis)
    return inside & ~core


def sprite(inside, color, edge=True):
    img = np.zeros((S, S, 4))
    img[inside] = (*color, 255)
    if edge:
        img[outline(inside)] = (*INK, 255)
    return img


def eyes(img, y, gap, r=3.3):
    for x in (16 - gap, 16 + gap):
        img[disc(x, y, r)] = (250, 250, 245, 255)
        img[disc(x, y + 0.6, r * 0.5)] = (*INK, 255)
    return img


hexagon = (abs(yy - 16) <= 13) & (np.sqrt(3) * abs(xx - 16) + abs(yy - 16) <= 26)
SPRITES = {
    "t": eyes(sprite(triangle(16, 1.5, 30.5, 30.5, 1.5, 30.5), (245, 145, 40)), 21, 4.2, 3.0),
    "s": eyes(sprite((abs(xx - 16) < 13) & (abs(yy - 16) < 13), (150, 90, 225)), 12.5, 5),
    "h": eyes(sprite(hexagon, (40, 185, 150)), 14, 5.2, 3.6),
    "dot": sprite(disc(16, 16, 8), (255, 80, 120), edge=False),
    "+": sprite(disc(16, 16, 13), (60, 190, 90)),
    "i": sprite(disc(16, 20, 9) | triangle(16, 3, 8.2, 17, 23.8, 17), (50, 110, 230)),
    "poof": sprite(disc(16, 16, 14) & ~disc(16, 16, 10), (245, 245, 250), edge=False),
}
points = np.cos(5 * (np.arctan2(yy - 17, xx - 16) + np.pi / 2))  # 1 at each of 5 points
SPRITES["*"] = sprite(np.hypot(xx - 16, yy - 17) < 6 + 8.5 * ((points + 1) / 2) ** 2, (250, 200, 50))
SPRITES["s"][stroke(10, 22, 22, 22)] = (*INK, 255)                # a flat mouth
SPRITES["h"][stroke(7, 7.5, 13.5, 10) | stroke(25, 7.5, 18.5, 10)] = (*INK, 255)  # frowning
SPRITES["dot"][disc(14, 14, 3.5)] = (255, 205, 220, 255)
SPRITES["+"][((abs(xx - 16) < 2.6) & (abs(yy - 16) < 8)) | ((abs(yy - 16) < 2.6) & (abs(xx - 16) < 8))] = (250, 250, 250, 255)
SPRITES["i"][disc(13, 19, 2.3)] = (190, 215, 255, 255)
for name in "tsh":  # flashing white when hit
    white = SPRITES[name].copy()
    white[..., :3] = mix(white[..., :3], 255, 0.7)
    SPRITES[name + "!"] = white

# your pen, which shoots ink; the second picture has a splash at the nib
PH, PW = 58, 40
py, px = np.mgrid[0:PH, 0:PW] + 0.5
NIB = (16.0, 10.0)
along = (px - NIB[0]) * 0.36 + (py - NIB[1]) * 0.93
across = -(px - NIB[0]) * 0.93 + (py - NIB[1]) * 0.36
PEN = np.zeros((PH, PW, 4))
PEN[(along > 15) & (abs(across) < 6.5)] = (40, 55, 120, 255)
PEN[(along > 17) & (across > -5) & (across < -2.5)] = (90, 110, 185, 255)
PEN[(along > 10) & (along <= 15) & (abs(across) < 6)] = (195, 200, 210, 255)
PEN[(along > 0) & (along <= 10) & (abs(across) < along * 0.6)] = (236, 226, 200, 255)
PEN[(along > 0) & (along <= 3.5) & (abs(across) < along * 0.6)] = (*INK, 255)
PEN[outline(PEN[..., 3] > 0)] = (*INK, 255)
PEN_FIRE = PEN.copy()
splash = ((px - NIB[0]) ** 2 + (py - NIB[1]) ** 2 < 30) | (
    (abs(px - NIB[0]) < 1.2) & (abs(py - NIB[1]) < 10)) | ((abs(py - NIB[1]) < 1.2) & (abs(px - NIB[0]) < 10))
PEN_FIRE[splash & (py < NIB[1] + 3)] = (110, 170, 255, 255)
PEN_BOLD = PEN_FIRE.copy()
PEN_BOLD[splash & (py < NIB[1] + 3)] = (250, 200, 50, 255)

# %%
# The game: everything that changes as you play is kept on `game`.
WALLS = {"#": 1, "%": 2, "&": 3, "E": 4}
SHUT, OPEN = 4, 5
KINDS = {  # hit points, speed, how near it comes, bite, dots it shoots, size
    "t": dict(hp=2, speed=2.4, keep=0.0, bite=8, shoots=0, size=0.6),
    "s": dict(hp=4, speed=1.2, keep=3.0, bite=0, shoots=1, size=0.65),
    "h": dict(hp=9, speed=1.5, keep=0.0, bite=15, shoots=3, size=0.9),
}
luck = np.random.default_rng()


class Shape:
    """An outlier."""

    def __init__(self, kind, x, y):
        self.kind, self.x, self.y = kind, x, y
        self.hp = KINDS[kind]["hp"]
        self.awake = False
        self.cool = 1.0  # seconds until it can attack again
        self.hurt = 0.0  # seconds left of its flash after a hit
        self.bob = luck.uniform(0, 2 * np.pi)


class Game:
    pass


game = Game()


def load(n):
    """Start level n: the walls, outliers and pickups of its map."""
    name = list(LEVELS)[n]
    rows = LEVELS[name].strip("\n").split("\n")
    w = max(map(len, rows))
    grid = np.ones((len(rows) + 2, w + 2), int)  # a wall all round, in case
    game.level, game.name = n, name
    game.shapes, game.items, game.dots, game.poofs = [], [], [], []
    game.x, game.y, game.a = 1.5, 1.5, 0.0
    for r, row in enumerate(rows):
        for c, ch in enumerate(row.ljust(w, "#")):
            x, y = c + 1.5, r + 1.5
            grid[r + 1, c + 1] = WALLS.get(ch, 0)
            if ch == "P":
                game.x, game.y = x, y
            elif ch in KINDS:
                game.shapes.append(Shape(ch, x, y))
            elif ch in "+i*":
                game.items.append((ch, x, y))
    game.grid = grid
    game.total = len(game.shapes)
    game.start = (game.hp, game.ink)
    game.far = None  # how far every square is from you (see `way`)
    game.cool = game.muzzle = game.flash = game.walked = game.bold = 0.0
    game.note, game.note_time = f"Level {n + 1}: {name}", 3.0


def new_game():
    game.hp, game.ink, game.kills = 100, 30, 0
    game.mode = "title"  # then "play", "dead" or "won"
    game.clock = 0.0
    load(0)


new_game()

# %%
# Moving about: walls stop you (and the outliers), and outliers that can't
# see you find their way along the shortest path.
from collections import deque


def blocked(x, y, r):
    """The wall a body of radius r would touch at (x, y), or 0."""
    g = game.grid
    for cx in (x - r, x + r):
        for cy in (y - r, y + r):
            if g[int(cy), int(cx)]:
                return g[int(cy), int(cx)]
    return 0


def slide(body, dx, dy, r):
    """Move by (dx, dy), sliding along walls. Returns the wall it bumped, or 0."""
    bump = blocked(body.x + dx, body.y, r)
    if not bump:
        body.x += dx
    wall = blocked(body.x, body.y + dy, r)
    if not wall:
        body.y += dy
    return bump or wall


def sees(x0, y0, x1, y1):
    """Whether no wall stands between two places."""
    t = np.linspace(0, 1, int(np.hypot(x1 - x0, y1 - y0) * 10) + 2)
    return not game.grid[(y0 + (y1 - y0) * t).astype(int), (x0 + (x1 - x0) * t).astype(int)].any()


def way():
    """Steps from every square to yours, through open squares: a breadth-first search."""
    g = game.grid.tolist()
    start = (int(game.y), int(game.x))
    far = {start: 0}
    todo = deque([start])
    while todo:
        r, c = todo.popleft()
        for n in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if not g[n[0]][n[1]] and n not in far:
                far[n] = far[(r, c)] + 1
                todo.append(n)
    game.far, game.far_from = far, start


def downhill(body):
    """The middle of the next square on the way to you."""
    r, c = int(body.y), int(body.x)
    best = min(((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)), key=lambda n: game.far.get(n, 1e9))
    if game.far.get(best, 1e9) >= game.far.get((r, c), 1e9):
        return game.x, game.y
    return best[1] + 0.5, best[0] + 0.5

# %%
# Drawing a frame. For each column of pixels a ray goes out from you until it
# meets a wall (a DDA walk through the squares, every column at once). Near
# walls are drawn tall and far ones short; the floor, the outliers and your
# pen go on the same picture.
W, H = 200, 120  # the picture, in pixels
FOV = 1.15  # how wide you see, in radians (about 66°)
F = W / 2 / np.tan(FOV / 2)  # pixels across for 1 unit at distance 1
CAM = np.tan(FOV / 2) * (2 * (np.arange(W) + 0.5) / W - 1)
ROW = np.arange(H)[:, None] + 0.5
FAR = 1.3  # shades a unit: how fast things fade
FLOORDIST = 0.5 * F / (np.arange(H // 2, H) + 0.5 - H / 2)  # each floor row's distance
FLOORSHADE = np.minimum(FLOORDIST * FAR, NS - 1).astype(int)
fade = np.linspace(0, 0.92, NS)[FLOORSHADE[::-1]][:, None, None]
CEILING = np.repeat(mix((62, 70, 96), FOG, fade), W, axis=1).astype(np.uint8)


def rays(a):
    """Each column's direction: straight ahead, plus a step along the camera plane."""
    c, s = np.cos(a), np.sin(a)
    return c - s * CAM, s + c * CAM


def cast(x, y, a):
    """Each column's distance to the wall it meets (straight-ahead distance, so walls
    aren't bent), which wall, which side, and where along the wall (0 to 1)."""
    rx, ry = rays(a)
    g = game.grid
    mx, my = np.full(W, int(x)), np.full(W, int(y))
    with np.errstate(divide="ignore", invalid="ignore"):
        ddx, ddy = abs(1 / rx), abs(1 / ry)
        nx = np.where(rx < 0, x - mx, mx + 1 - x) * ddx  # to the next line x = whole number
        ny = np.where(ry < 0, y - my, my + 1 - y) * ddy
    sx, sy = np.where(rx < 0, -1, 1), np.where(ry < 0, -1, 1)
    wall, side = np.zeros(W, int), np.zeros(W, bool)
    going = np.ones(W, bool)
    for _ in range(sum(g.shape)):
        across = going & (nx < ny)
        down = going & ~(nx < ny)
        mx, nx = mx + sx * across, np.where(across, nx + ddx, nx)
        my, ny = my + sy * down, np.where(down, ny + ddy, ny)
        side = np.where(going, down, side)
        met = going & (g[my, mx] > 0)
        wall[met] = g[my, mx][met]
        going &= ~met
        if not going.any():
            break
    dist = np.maximum(np.where(side, ny - ddy, nx - ddx), 0.02)
    at = np.where(side, x + dist * rx, y + dist * ry)
    at -= np.floor(at)
    at = np.where((~side & (rx < 0)) | (side & (ry > 0)), 1 - at, at)  # not mirrored
    return dist, wall, side, at


def paste(frame, img, x0, y0):
    """Put a picture with alpha on the frame, its top left corner at (x0, y0)."""
    h, w = img.shape[:2]
    top, left = max(0, -y0), max(0, -x0)
    bottom, right = min(h, H - y0), min(w, W - x0)
    if bottom <= top or right <= left:
        return
    part = img[top:bottom, left:right]
    region = frame[y0 + top:y0 + bottom, x0 + left:x0 + right]
    solid = part[..., 3] > 0
    region[solid] = part[..., :3][solid]


def billboards(frame, x, y, a):
    """Outliers, pickups and dots: pictures that always face you, far ones first,
    hidden where a wall in that column is nearer."""
    c, s = np.cos(a), np.sin(a)
    things = []
    for sh in game.shapes:
        lift = 0.1 + 0.06 * np.sin(3 * game.clock + sh.bob)  # they hover
        things.append((sh.x, sh.y, sh.kind + ("!" if sh.hurt > 0 else ""), KINDS[sh.kind]["size"], lift))
    things += [(ix, iy, ch, 0.4, 0.0) for ch, ix, iy in game.items]
    things += [(d[0], d[1], "dot", 0.22, 0.4) for d in game.dots]
    things += [(p[0], p[1], "poof", 0.9 - p[2], 0.15) for p in game.poofs]
    seen = []
    for tx, ty, name, size, lift in things:
        depth = (tx - x) * c + (ty - y) * s
        if depth > 0.15:
            seen.append((depth, -(tx - x) * s + (ty - y) * c, name, size, lift))
    for depth, off, name, size, lift in sorted(seen, reverse=True):
        img, px_size = SPRITES[name], F * size / depth
        x0 = W / 2 + F * off / depth - px_size / 2
        y1 = H / 2 + F * (0.5 - lift) / depth
        y0 = y1 - px_size
        cols = np.arange(max(0, int(x0)), min(W, int(x0 + px_size) + 1))
        cols = cols[game.zbuf[cols] > depth]
        rows = np.arange(max(0, int(y0)), min(H, int(y1) + 1))
        if not len(cols) or not len(rows):
            continue
        u = ((cols + 0.5 - x0) * S / px_size).astype(int).clip(0, S - 1)
        v = ((rows + 0.5 - y0) * S / px_size).astype(int).clip(0, S - 1)
        part = img[v[:, None], u[None, :]]
        fog = min(depth * FAR, NS - 1) / (NS - 1) * 0.92
        r, k = np.ix_(rows, cols)
        region = frame[r, k]
        solid = part[..., 3] > 0
        region[solid] = mix(part[..., :3], FOG, fog)[solid]
        frame[r, k] = region


def render():
    """The view from where you stand, as an H × W × 3 array of bytes."""
    x, y, a = game.x, game.y, game.a
    dist, wall, side, at = cast(x, y, a)
    game.zbuf = dist
    frame = np.empty((H, W, 3), np.uint8)
    frame[: H // 2] = CEILING
    # the floor: where each pixel's ray comes down to the ground
    rx, ry = rays(a)
    u = ((x + FLOORDIST[:, None] * rx) * T).astype(int) & (T - 1)
    v = ((y + FLOORDIST[:, None] * ry) * T).astype(int) & (T - 1)
    frame[H // 2:] = FLOOR[(FLOORSHADE[:, None] * T + v) * T + u]
    # the walls: each column's texture, stretched to its height
    tall = F / dist
    tv = (ROW - (H - tall) / 2) * (T / tall)
    on = (tv >= 0) & (tv < T)
    shade = np.minimum(dist * FAR, NS - 1).astype(int)
    first = (((side * NS + shade) * NT + wall) * T)[None, :]
    tu = np.minimum(at * T, T - 1).astype(int)[None, :]
    frame[on] = WALL[((first + tv.astype(int)) * T + tu)[on]]
    billboards(frame, x, y, a)
    # your pen, bobbing as you walk and kicking back when it shoots
    bob = 2.5 * np.sin(7 * game.walked)
    pen = (PEN_BOLD if game.bold > 0 else PEN_FIRE) if game.muzzle > 0 else PEN
    paste(frame, pen, W // 2 - 14 + int(bob), H - PH + 6 + int(abs(bob)) + (3 if game.muzzle > 0 else 0))
    # the crosshair
    for d in (-4, -3, 3, 4):
        frame[H // 2 + d, W // 2] = frame[H // 2, W // 2 + d] = (240, 240, 240)
    # health (green to red) and ink (blue) along the bottom
    frame[H - 7:H - 2, 3:55] = INK
    frame[H - 6:H - 3, 4:4 + int(max(0, game.hp) / 2)] = mix((220, 50, 40), (70, 200, 90), max(0, game.hp) / 100)
    frame[H - 7:H - 2, W - 55:W - 3] = INK
    if game.bold > 0:  # bold ink: the bar shows the seconds left, in gold
        frame[H - 6:H - 3, W - 54:W - 54 + int(5 * game.bold)] = (250, 200, 50)
    else:
        frame[H - 6:H - 3, W - 54:W - 54 + int(min(game.ink, 50))] = (70, 130, 245)
    if game.flash > 0:  # hurt
        frame[:] = mix(frame, (210, 30, 30), min(0.5, game.flash * 2))
    if game.mode == "dead":
        frame[:] = mix(frame, (120, 10, 10), 0.55)
    elif game.mode == "won":
        frame[:] = mix(frame, (245, 205, 80), 0.35)
    return frame

# %%
# The screen, and a map in its corner (M shows or hides it). The picture is
# 16 units wide; everything else on the graph is plotted around it.
TOP = 16 * H / W
screen = threo.image(render(), extent=(0, 16, 0, TOP))
threo.plot(screen)
threo.viewport(-0.4, 16.4, -1.2, TOP + 1.1)
threo.grid(False, axes=False)

MAPCOLORS = np.array([(16, 18, 28, 200), (70, 110, 200, 230), (60, 160, 90, 230), (230, 130, 50, 230),
                      (150, 135, 90, 230), (245, 205, 80, 255)], np.uint8)
area = threo.image(MAPCOLORS[game.grid])
you = threo.pointarray([(0, 0)])
facing = threo.pointarray([(0, 0), (0, 0)])
them = threo.pointarray([])
maps = [threo.plot(area), threo.plot(facing, connect=True, color="white", width=2),
        threo.plot(you, color="white", size=7, drag=False), threo.plot(them, color="orange", size=5, drag=False)]
shown = {}


def show_map():
    g = game.grid
    s = min(4.5 / g.shape[1], 3.0 / g.shape[0])  # units a square
    x0, y1 = 16 - 0.2 - g.shape[1] * s, TOP - 0.2
    if shown.get("map") != (game.level, g.max(), g.shape):  # a new level, or the exit opened
        area.pixels = MAPCOLORS[g]
        area.extent = (x0, x0 + g.shape[1] * s, y1 - g.shape[0] * s, y1)
        shown["map"] = (game.level, g.max(), g.shape)

    def at(x, y):
        return x0 + x * s, y1 - y * s

    you.set([at(game.x, game.y)])
    facing.set([at(game.x, game.y), at(game.x + 1.5 * np.cos(game.a), game.y + 1.5 * np.sin(game.a))])
    them.set([at(sh.x, sh.y) for sh in game.shapes])


show_map()

# %%
# The rules: shooting, being hurt, what the outliers do, and picking things up.
def note(text, seconds=2.5):
    game.note, game.note_time = text, seconds


def hurt(n):
    game.hp -= n
    game.flash = 0.3


def hit(sh, damage=1):
    sh.hp -= damage
    sh.hurt, sh.awake = 0.15, True
    if sh.hp <= 0:
        game.shapes.remove(sh)
        game.poofs.append([sh.x, sh.y, 0.35])
        game.kills += 1
        if not game.shapes:
            game.grid[game.grid == SHUT] = OPEN
            note("That's every outlier: the exit is open!", 4)


def fire():
    """Shoot ink straight ahead: it hits the nearest outlier in line (or very nearly: keys
    turn you in steps), if a wall isn't nearer. Bold ink hits twice as hard, faster, for free."""
    if game.mode != "play" or game.cool > 0:
        return
    if game.bold > 0:
        game.cool, game.muzzle = 0.18, 0.1
    elif game.ink <= 0:
        note("Out of ink! Blue drops are more.")
        game.cool = 0.5
        return
    else:
        game.ink -= 1
        game.cool, game.muzzle = 0.28, 0.1
    c, s = np.cos(game.a), np.sin(game.a)
    wall = game.zbuf[W // 2] if game.zbuf is not None else 1e9
    target = None
    for sh in game.shapes:
        dx, dy = sh.x - game.x, sh.y - game.y
        depth, off = dx * c + dy * s, -dx * s + dy * c
        if 0 < depth < wall and abs(off) < KINDS[sh.kind]["size"] * 0.45 + 0.06 * depth:
            if target is None or depth < target[0]:
                target = (depth, sh)
        if dx * dx + dy * dy < 64:
            sh.awake = True  # they hear it
    if target:
        hit(target[1], 2 if game.bold > 0 else 1)


def think(sh, dt):
    """One outlier's move: once it has seen you it comes for you, bites up close,
    and squares and hexagons shoot dots."""
    k = KINDS[sh.kind]
    sh.hurt -= dt
    sh.cool -= dt
    dx, dy = game.x - sh.x, game.y - sh.y
    d = max(np.hypot(dx, dy), 1e-6)
    sight = d < 14 and sees(sh.x, sh.y, game.x, game.y)
    if not sh.awake:
        sh.awake = sight and d < 9
        return
    tx, ty = (game.x, game.y) if sight else downhill(sh)
    if (d > k["keep"] + 0.5 or not sight) and d > 0.6:
        ux, uy = tx - sh.x, ty - sh.y
        n = max(np.hypot(ux, uy), 1e-6)
        slide(sh, ux / n * k["speed"] * dt, uy / n * k["speed"] * dt, 0.25)
    for other in game.shapes:  # don't stand in each other
        ox, oy = sh.x - other.x, sh.y - other.y
        if other is not sh and 0 < ox * ox + oy * oy < 0.25:
            slide(sh, ox * 2 * dt, oy * 2 * dt, 0.25)
    if k["bite"] and d < 0.8 and sh.cool <= 0:
        hurt(k["bite"])
        sh.cool = 0.8
    elif k["shoots"] and sight and d < 12 and sh.cool <= 0:
        aim = np.arctan2(dy, dx)
        for spread in np.linspace(-0.2, 0.2, k["shoots"]) if k["shoots"] > 1 else [0.0]:
            vx, vy = np.cos(aim + spread), np.sin(aim + spread)
            game.dots.append([sh.x + 0.4 * vx, sh.y + 0.4 * vy, 4.5 * vx, 4.5 * vy])
        sh.cool = luck.uniform(1.4, 2.4)


def fly(dt):
    """Dots fly until they hit a wall, or you."""
    flying = []
    for d in game.dots:
        d[0] += d[2] * dt
        d[1] += d[3] * dt
        if game.grid[int(d[1]), int(d[0])]:
            continue
        if np.hypot(d[0] - game.x, d[1] - game.y) < 0.35:
            hurt(9)
            continue
        flying.append(d)
    game.dots = flying


def pick_up():
    left = []
    for ch, x, y in game.items:
        near = np.hypot(x - game.x, y - game.y) < 0.6
        if near and ch == "+" and game.hp < 100:
            game.hp = min(100, game.hp + 25)
            note("Mended: +25 health")
        elif near and ch == "i" and game.ink < 99:
            game.ink = min(99, game.ink + 20)
            note("+20 ink")
        elif near and ch == "*":
            game.bold = 10.0
            note("Bold ink! Shots hit twice as hard and cost nothing, for 10 seconds.", 3)
        else:
            left.append((ch, x, y))
    game.items = left


def walk(ahead, aside, dt, speed=3.2):
    """Walk (and step sideways) for dt seconds; walking into the open exit ends the level."""
    c, s = np.cos(game.a), np.sin(game.a)
    mx, my = ahead * c - aside * s, ahead * s + aside * c
    n = np.hypot(mx, my)
    if not n:
        return
    bump = slide(game, mx / n * speed * dt, my / n * speed * dt, 0.22)
    game.walked += dt
    if bump == OPEN:
        if game.level + 1 < len(LEVELS):
            load(game.level + 1)
        else:
            game.mode = "won"
    elif bump == SHUT and game.note_time < 0:
        note(f"The exit opens once every outlier is gone ({len(game.shapes)} left).")


def start():
    """Space: start, try the level again, or play again."""
    if game.mode == "title":
        game.mode, game.a, game.cool = "play", 0.0, 0.4
        note(f"Level 1: {game.name}", 3)
    elif game.mode == "dead":
        game.hp, game.ink = 100, max(game.start[1], 30)
        load(game.level)
        game.mode, game.cool = "play", 0.4
    elif game.mode == "won":
        new_game()


def step(dt):
    """Everything that happens in dt seconds."""
    game.clock += dt
    game.note_time -= dt
    game.flash, game.muzzle, game.cool = max(0, game.flash - dt), max(0, game.muzzle - dt), game.cool - dt
    game.bold = max(0, game.bold - dt)
    for p in game.poofs:
        p[2] -= dt
    game.poofs = [p for p in game.poofs if p[2] > 0]
    if game.mode == "title":
        game.a += 0.3 * dt  # look around while waiting
        return
    if game.mode != "play":
        return
    key = threo.keydown
    game.a += (key("right") - key("left")) * 2.2 * dt
    walk((key("up") or key("w")) - (key("down") or key("s")), key("d") - key("a"), dt)
    if game.mode != "play":
        return
    if key("space"):
        fire()
    pick_up()
    if game.far is None or game.far_from != (int(game.y), int(game.x)):
        way()
    for sh in list(game.shapes):
        think(sh, dt)
    fly(dt)
    if game.hp <= 0:
        game.mode = "dead"

# %%
# What the labels say. The loop sets these only when they change, so the
# labels' cell runs only then.
status = threo.state("")
message = threo.state("")


def show_text():
    s = f"health {max(0, round(game.hp))}    ink {game.ink}    outliers {len(game.shapes)} of {game.total}" \
        f"    level {game.level + 1}: {game.name}"
    if game.bold > 0:
        s += f"    bold ink {int(np.ceil(game.bold))}s"
    if game.mode == "title":
        m = "OUTLIERS. Click the picture, then press space to start."
    elif game.mode == "dead":
        m = "The outliers got you. Press space to try this level again."
    elif game.mode == "won":
        m = f"Every outlier is gone from every level: {game.kills} of them. Space plays again."
    else:
        m = game.note if game.note_time > 0 else ""
    if status.value != s:
        status.value = s
    if message.value != m:
        message.value = m


show_text()

# %%
threo.plot(threo.label(status.value, (0, -0.75)), color="#3a3f55")
if message.value:
    threo.plot(threo.label(message.value, (0, TOP + 0.2)), color="#c2410c")

# %%
# Keys: space starts (and shoots while you play), M shows or hides the map.
@threo.on_key("space")
def space():
    start()


@threo.on_key("m")
def toggle_map():
    for h in maps:
        h.hidden = not h.hidden

# %%
# The game loop: everything moves, then a new picture.
@threo.loop(fps=30)
def play(dt):
    step(min(dt, 0.1))
    screen.pixels = render()
    show_map()
    show_text()

# %%
# On a phone, play with these.
threo.button("⟲", lambda: setattr(game, "a", game.a - 0.35))
threo.button("▲", lambda: [walk(1, 0, 0.05) for _ in range(5)])
threo.button("⟳", lambda: setattr(game, "a", game.a + 0.35))
threo.button("shoot", fire)
threo.button("start", start)
