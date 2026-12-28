"""The Outliers example (a first-person shooter in the app's examples) runs in a real kernel:
all of its levels can be played through, and its outliers hunt, shoot and can be shot."""

import pathlib

import numpy as np
import pytest
from test_kernel import Harness, run

from threo.kernel import split_source

GAME = pathlib.Path(__file__).resolve().parents[2] / "app" / "src" / "state" / "outliers.py"
pytestmark = pytest.mark.skipif(not GAME.exists(), reason="the 3odesic app's sources aren't here")


class Player:
    def __init__(self):
        self.h = Harness()
        self.cells = split_source(GAME.read_text(encoding="utf-8"))

    async def open(self):
        await self.h.sync(*self.cells, origin="explicit")
        bad = {c: r["status"] for c, r in self.h.results.items() if r["status"] != "ok"}
        assert bad == {}
        self.g = self.h.k.g
        self.game = self.g["game"]
        self.loop = next(iter(self.h.k.loops.values()))

    async def key(self, name, down=True):
        await self.h.k.handle({"type": "key", "key": name, "down": down})

    async def press(self, name):
        await self.key(name)
        await self.key(name, False)

    async def tick(self, n=1):
        for _ in range(n):
            self.h.k._tick(self.loop, 1 / 30)
            await self.h.k._propagate("loop")
            self.h.k._emit_update()
        errors = {c: r.get("callbackError") for c, r in self.h.results.items() if r.get("callbackError")}
        assert errors == {}

    def free_spot_near(self, x, y):
        """An open square 1.5 to 3 units from (x, y) whose middle has a clear shot at it."""
        g = self.game.grid
        for r in range(g.shape[0]):
            for c in range(g.shape[1]):
                d = np.hypot(c + 0.5 - x, r + 0.5 - y)
                if g[r, c] or not 1.5 < d < 3:
                    continue
                dist = self.g["cast"](c + 0.5, r + 0.5, np.arctan2(y - r - 0.5, x - c - 0.5))[0]
                if dist[self.g["W"] // 2] > d:
                    return c + 0.5, r + 0.5
        raise AssertionError(f"nowhere to stand near {x, y}")

    async def clear_level(self):
        game = self.game
        game.ink = 99
        while game.shapes:
            sh = game.shapes[0]
            game.x, game.y = self.free_spot_near(sh.x, sh.y)
            for _ in range(200):
                if sh not in game.shapes:
                    break
                game.hp = 100  # it's the shooting being tested here
                depth = np.hypot(sh.x - game.x, sh.y - game.y)
                if game.zbuf[self.g["W"] // 2] < depth:
                    game.x, game.y = self.free_spot_near(sh.x, sh.y)  # it went behind a corner
                game.a = np.arctan2(sh.y - game.y, sh.x - game.x)
                await self.key("space")
                await self.tick()
            await self.key("space", False)
            assert sh not in game.shapes
        assert (game.grid == self.g["OPEN"]).sum() == 1

    async def walk_out(self):
        game = self.game
        (r,), (c,) = np.nonzero(game.grid == self.g["OPEN"])
        for nr, nc, a in ((r, c - 1, 0.0), (r, c + 1, np.pi), (r - 1, c, np.pi / 2), (r + 1, c, -np.pi / 2)):
            if 0 <= nr < game.grid.shape[0] and 0 <= nc < game.grid.shape[1] and not game.grid[nr, nc]:
                game.x, game.y, game.a = nc + 0.5, nr + 0.5, a
                break
        level = game.level
        await self.key("up")
        for _ in range(30):
            await self.tick()
            if game.level != level or game.mode != "play":
                break
        await self.key("up", False)


def test_every_level_can_be_played_through():
    async def go():
        p = Player()
        await p.open()
        game = p.game
        assert game.mode == "title" and p.g["message"].value.startswith("OUTLIERS")
        pixels = p.g["screen"].pixels
        assert pixels.shape == (p.g["H"], p.g["W"], 4) and pixels[..., :3].std() > 10  # a picture, not a blank
        await p.press("space")
        await p.tick()
        assert game.mode == "play" and game.a == 0 and game.level == 0
        levels = len(p.g["LEVELS"])
        for n in range(levels):
            assert game.level == n
            await p.clear_level()
            await p.walk_out()
        assert game.mode == "won"
        assert game.kills == sum(sum(map(text.count, "tsh")) for text in p.g["LEVELS"].values())
        await p.tick()
        assert "Space plays again" in p.g["message"].value
        await p.press("space")
        assert game.mode == "title" and game.level == 0 and game.hp == 100
        p.h.k.close()

    run(go())


def test_walking_turning_and_walls():
    async def go():
        p = Player()
        await p.open()
        game = p.game
        await p.press("space")
        x0 = game.x
        await p.key("up")
        await p.tick(15)
        await p.key("up", False)
        assert game.x > x0 + 1  # half a second's walk
        await p.key("up")
        await p.tick(60)
        await p.key("up", False)
        assert game.x < 6 - 0.2  # the wall stops you
        await p.key("left")
        await p.tick(10)
        await p.key("left", False)
        assert game.a < -0.5
        before = p.g["screen"]._version
        await p.tick()
        assert p.g["screen"]._version == before + 1  # a new picture every frame
        p.h.k.close()

    run(go())


def test_outliers_find_you_round_walls_and_bite():
    async def go():
        p = Player()
        await p.open()
        game = p.game
        await p.press("space")
        await p.tick()
        tri = next(s for s in game.shapes if s.kind == "t")
        others = [s for s in game.shapes if s is not tri]
        for s in others:
            game.shapes.remove(s)
        game.x, game.y = 2.5, 11.5  # the bottom-left room, out of its sight
        assert not p.g["sees"](tri.x, tri.y, game.x, game.y)
        tri.awake = True
        for _ in range(300):
            await p.tick()
            if game.hp < 100:
                break
        assert game.hp < 100 and np.hypot(tri.x - game.x, tri.y - game.y) < 1
        p.h.k.close()

    run(go())


def test_squares_shoot_and_dying_restarts_the_level():
    async def go():
        p = Player()
        await p.open()
        game = p.game
        await p.press("space")
        await p.tick()
        sq = next(s for s in game.shapes if s.kind == "s")
        game.shapes[:] = [sq]
        game.x, game.y = sq.x - 2, sq.y  # in its sight, across the room
        assert p.g["sees"](game.x, game.y, sq.x, sq.y)
        sq.awake, sq.cool = True, 0
        for _ in range(120):
            await p.tick()
            if game.hp < 100:
                break
        assert game.hp == 91  # one dot
        game.hp = 1
        sq.cool = 0
        for _ in range(120):
            await p.tick()
            if game.mode == "dead":
                break
        assert game.mode == "dead" and "try this level again" in p.g["message"].value
        await p.press("space")
        assert game.mode == "play" and game.hp == 100 and game.level == 0 and len(game.shapes) == 3  # all back
        p.h.k.close()

    run(go())


def test_bold_ink_hits_twice_as_hard_for_free_then_wears_off():
    async def go():
        p = Player()
        await p.open()
        game = p.game
        await p.press("space")
        await p.tick()
        game.items.append(("*", game.x + 0.3, game.y))
        await p.tick()
        assert game.bold > 9 and "Bold ink" in p.g["message"].value
        assert "bold ink 10s" in p.g["status"].value
        sq = next(s for s in game.shapes if s.kind == "s")
        game.shapes[:] = [sq]
        game.x, game.y, game.a = sq.x - 2, sq.y, 0.0
        ink = game.ink
        await p.tick()
        game.cool = 0  # starting the game holds fire for a moment
        p.g["fire"]()
        assert sq.hp == 2 and game.ink == ink  # 4 hit points, less 2
        await p.tick(301)  # ten seconds later
        assert game.bold == 0 and "bold" not in p.g["status"].value
        game.cool = 0
        game.a = np.arctan2(sq.y - game.y, sq.x - game.x)
        await p.tick()
        p.g["fire"]()
        assert sq.hp == 1 and game.ink == ink - 1
        p.h.k.close()

    run(go())
