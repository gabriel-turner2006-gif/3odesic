import numpy as np
from test_kernel import Harness, run

import threo
from threo._runtime import RT
from threo.ink import Ink, raster, split
from threo.models import LETTERS, _read_letters
from threo.plotting import _ser_ink


def test_strokes_that_overlap_side_to_side_are_one_letter():
    strokes = [
        [(0, 0), (0, 2)],              # l
        [(2, 0), (2, 1.2)],            # stem of an i …
        [(2.05, 1.6)],                 # … and its dot (a tap), drawn after
        [(4, 0), (4, 2)],              # t: the stem …
        [(3.6, 1.4), (4.4, 1.4)],      # … and its bar
        [(6, 0), (7, 1)],              # x, the first stroke …
        [(6, 1), (7, 0)],              # … and the second
    ]
    assert split(strokes) == [[0], [1, 2], [3, 4], [5, 6]]
    # left to right, whatever order they were written in
    assert split([[(5, 0), (5, 1)], [(0, 0), (0, 1)]]) == [[1], [0]]
    # letters that only touch stay apart
    assert len(split([[(0, 0), (1, 1)], [(0.95, 0), (2, 1)]])) == 2


def test_a_stroke_across_two_letters_joins_them():
    # an H: both sides first, then the bar
    h = [[(0, 0), (0, 3)], [(1.6, 0), (1.6, 3)], [(0, 1.5), (1.6, 1.5)]]
    assert split(h) == [[0, 1, 2]]
    # an A: two slopes that only meet at the top, then the bar
    a = [[(0, 0), (0.8, 3)], [(0.8, 3), (1.6, 0)], [(0.4, 1.2), (1.2, 1.2)]]
    assert split(a) == [[0, 1, 2]]
    # a short stroke over the gap between two wide letters joins only one of them
    box = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
    two = [box, [(x + 1.1, y) for x, y in box], [(0.8, 0.5), (1.3, 0.5)]]
    assert len(split(two)) == 2
    # the bar of a t that reaches the next letter doesn't take it in
    th = [[(0, 0), (0, 3)], [(0.6, 0), (0.6, 3), (0.6, 1.5), (1.4, 1.5), (1.4, 0)], [(-0.4, 2), (0.65, 2)]]
    assert split(th) == [[0, 2], [1]]


def test_a_letter_looks_the_same_at_any_size_or_place():
    small = raster([[(0, 0), (0, 1)], [(0, 0), (0.5, 0)]])
    big = raster([[(10, 10), (10, 30)], [(10, 10), (20, 10)]])
    assert small.shape == (28, 28) and 0 <= small.min() and small.max() <= 1
    assert np.allclose(small, big, atol=0.05)
    # row 0 is the top: the L's foot is in the bottom half
    assert big[20:].sum() > big[:8].sum()
    assert raster([]).sum() == 0
    assert raster([[(3, 3)]]).sum() > 0  # a dot shows


def test_ink_strokes_and_letters():
    ink = Ink([[(0, 0), (0, 2)], [(1, 0), (1, 2)]])
    assert len(ink) == 2 and ink.bounds == (0.0, 1.0, 0.0, 2.0)
    assert isinstance(ink[0], threo.PointArray) and len(ink[0]) == 2
    assert [len(lt) for lt in ink.letters()] == [1, 1]
    ink.add([(2, 0)])
    ink.undo()
    assert len(ink) == 2
    ink.clear()
    assert len(ink) == 0 and repr(ink) == "ink(0 strokes)"
    ink.add([(np.nan, 1), (0, 0), (1, 1)])  # bad points are dropped
    assert ink.strokes[0].shape == (2, 2)


def test_strokes_drawn_on_the_graph_reach_the_ink_and_rerun_its_readers():
    async def go():
        h = Harness()
        await h.sync("ink = threo.ink()", "n = len(ink)", "k = len(ink.letters())")
        obj = next(o["obj"] for o in h.ops if o["op"] == "upsert" and o["obj"]["kind"] == "ink")
        assert obj["style"]["color"] and h.value("n") == 0
        await h.k.handle({"type": "ink", "id": obj["id"], "xs": [0, 0], "ys": [0, 2]})
        await h.k.handle({"type": "ink", "id": obj["id"], "xs": [1], "ys": [1]})
        assert h.value("n") == 2 and h.value("k") == 2
        assert h.runs("c0") == 1  # the ink's own cell doesn't re-run, so the strokes stay
        xs = _ser_ink(RT.scene.get(obj["id"]))["xs"]
        assert len(xs) == 4 and np.isnan(xs[2])  # strokes are separated by NaN
        await h.k.handle({"type": "ink", "id": "nothing", "xs": [0], "ys": [0]})  # ignored
        assert h.value("n") == 2
        h.k.close()

    run(go())


def _probs(*letters: str) -> np.ndarray:
    p = np.full((len(letters), len(LETTERS)), 0.001)
    for row, ch in zip(p, letters):
        row[LETTERS.index(ch)] = 1.0
    return p / p.sum(axis=1, keepdims=True)


def read(letters: str, bounds: list) -> str:
    return "".join(c for c, _ in _read_letters(_probs(*letters), bounds))


def test_same_shape_letters_take_their_case_from_their_height():
    # "Go": the o is half as tall as the G
    assert read("GO", [(0, 1, 0, 2), (1.2, 2, 0, 1)]) == "Go"
    # "OK": as tall as the K
    assert read("oK", [(0, 1, 0, 2), (1.2, 2, 0, 2)]) == "OK"
    # "Sam": compared with the small a, the s is a capital
    assert read("saM", [(0, 1, 0, 2), (1, 2, 0, 1), (2, 3, 0, 1)]) == "Sam"
    # "sea": all the same height as the small e and a
    assert read("Sea", [(0, 1, 0, 1), (1, 2, 0, 1), (2, 3, 0, 1)]) == "sea"
    # p's top is at the small letters' height even though it reaches below the line
    assert read("hP", [(0, 1, 0, 2), (1, 2, -0.8, 1)]) == "hp"
    # only same-shape letters: one that stands well above the others is a capital
    assert read("so", [(0, 1, 0, 2), (1, 2, 0, 1)]) == "So"
    assert read("O", [(0, 1, 0, 1)]) == "o"
    # a letter's probability counts both cases
    two = _probs("c")
    two[0, LETTERS.index("C")] = two[0, LETTERS.index("c")]
    two /= two.sum()
    (ch, p), = _read_letters(two, [(0, 1, 0, 1)])
    assert ch == "c" and p > 0.9


def test_a_word_is_letters_or_a_number():
    def probs(*rows):  # each row: {letter: probability}
        p = np.full((len(rows), len(LETTERS)), 0.001)
        for r, guesses in zip(p, rows):
            for ch, q in guesses.items():
                r[LETTERS.index(ch)] = q
        return p / p.sum(axis=1, keepdims=True)

    flat = [(i, i + 1, 0, 1) for i in range(4)]
    # among letters, a likely 0 is an o and a likely 1 an l
    word = probs({"G": 1}, {"0": 0.6, "o": 0.3}, {"1": 0.5, "l": 0.4}, {"d": 1})
    tops = [(0, 1, 0, 2), (1, 2, 0, 1), (2, 3, 0, 2), (3, 4, 0, 2)]
    assert "".join(c for c, _ in _read_letters(word, tops)) == "Gold"
    # among digits, a likely o is a 0
    year = probs({"2": 1}, {"o": 0.6, "0": 0.3}, {"2": 1}, {"6": 1})
    assert "".join(c for c, _ in _read_letters(year, flat)) == "2026"
    # a digit the network is sure of stays, and so does one on its own
    sure = probs({"a": 1}, {"b": 1}, {"5": 0.95, "s": 0.03}, {"c": 1})
    assert "".join(c for c, _ in _read_letters(sure, flat))[2] == "5"
    assert _read_letters(probs({"0": 0.6, "o": 0.3}), flat[:1])[0][0] == "0"


def test_an_I_or_an_l_takes_its_case_from_the_word():
    def word(*rows):
        p = np.full((len(rows), len(LETTERS)), 0.001)
        for r, guesses in zip(p, rows):
            for ch, q in guesses.items():
                r[LETTERS.index(ch)] = q
        p /= p.sum(axis=1, keepdims=True)
        tall, small = (0, 1, 0, 2), (0, 1, 0, 1)
        bounds = [(i, i + 1, *(small if set(r) <= set("eon") else tall)[2:]) for i, r in enumerate(rows)]
        return _read_letters(p, bounds)

    bar, bar_l = {"I": 0.3, "l": 0.28}, {"l": 0.3, "I": 0.28}
    hello = word({"H": 1}, {"e": 1}, bar, bar, {"o": 1})
    assert "".join(c for c, _ in hello) == "Hello"
    assert hello[2].p > 0.5  # how sure it is of the stroke, either way
    assert "".join(c for c, _ in word({"H": 1}, bar_l, {"L": 1}, {"L": 1})) == "HILL"
    # a first letter keeps the network's pick, unless the rest is in capitals
    assert "".join(c for c, _ in word(bar, {"n": 1})) == "In"
    assert "".join(c for c, _ in word(bar_l, {"o": 1})) == "lo"
    assert "".join(c for c, _ in word(bar_l, {"T": 1})) == "IT"
    # the network is sure: it stays
    assert "".join(c for c, _ in word({"H": 1}, {"e": 1}, {"I": 0.9, "l": 0.05}, {"o": 1})) == "HeIo"


def test_what_is_written_is_kept_with_the_graph_and_comes_back():
    import json

    async def go():
        h = Harness()
        sent = {}

        def emit(text, bufs):
            sent.update(json.loads(text).get("ink") or {})
            h._emit(text, bufs)

        h.k.emit = emit
        await h.sync("ink = threo.ink()\nthreo.button('clear', ink.clear)", "n = len(ink)")
        pid = next(o["obj"]["id"] for o in h.ops if o["op"] == "upsert" and o["obj"]["kind"] == "ink")
        assert sent == {}
        await h.k.handle({"type": "ink", "id": pid, "xs": [0, 0.5], "ys": [0, 2.25]})
        await h.k.handle({"type": "ink", "id": pid, "xs": [1], "ys": [1]})
        assert sent == {"c0": [[[0, 0, 0.5, 2.25], [1, 1]]]}  # each stroke as x, y, x, y, …
        # the ink's cell runs again (its code was edited): what was written stays
        await h.edit("c0", "ink = threo.ink(color='blue')\nthreo.button('clear', ink.clear)")
        assert h.value("n") == 2 and h.runs("c0") == 2

        kept = dict(sent)

        # cleared with its button: nothing is kept
        clear = next(w for w in h.k.widgets.values() if w.describe()["label"] == "clear")
        await h.k.handle({"type": "widget", "id": clear.id})
        assert sent == {"c0": None} and h.value("n") == 0
        h.k.close()

        # a new Python, given the graph's ink with its cells, starts with it
        h2 = Harness()
        await h2.k.handle({"type": "sync", "cells": h.cells, "origin": "load", "ink": kept})
        assert h2.value("n") == 2 and h2.value("ink").strokes[0].tolist() == [[0, 0], [0.5, 2.25]]
        h2.k.close()

    run(go())


def test_kept_ink_replaces_the_starting_strokes_and_code_drawing_isnt_kept():
    async def go():
        h = Harness()
        await h.k.handle({"type": "sync", "origin": "load", "cells": [
            {"id": "a", "code": "ink = threo.ink([[(0, 0), (1, 1)]])\nink.add([(5, 5)])"},
            {"id": "b", "code": "n = len(ink)"},
        ], "ink": {"a": [[[2, 2, 3, 3], [4, 4]]], "nothing": [[[1, 1]]]}})
        # two kept strokes instead of the one it starts with, and the one its code adds
        assert h.value("n") == 3
        assert h.k._take_ink() == {}  # the code's own stroke isn't kept: it runs again
        # the graph's ink changes (another graph's, or undone): the ink's cell runs again with it
        await h.k.handle({"type": "sync", "origin": "load", "cells": [
            {"id": "a", "code": "ink = threo.ink([[(0, 0), (1, 1)]])\nink.add([(5, 5)])"},
            {"id": "b", "code": "n = len(ink)"},
        ], "ink": {}})
        assert h.value("n") == 2
        h.k.close()

    run(go())


def test_ink_from_elsewhere_is_checked():
    from threo.kernel import MAX_INK_NUMBERS, parse_ink

    kept = parse_ink({
        "a": [[[0, 0, 1, 1], [1, 2, 3], "x", [None, 1], [float("nan"), 1, 2, 2]], "not a list"],
        "b": "x", 3: [[[0, 0]]], "c": [[]],
        "d": [[[0.0] * (MAX_INK_NUMBERS + 2)]],
    })
    assert list(kept) == ["a"]
    a, = kept["a"][:1]
    assert [s.tolist() for s in a] == [[[0, 0], [1, 1]], [[2, 2]]]
    assert parse_ink(None) == {} and parse_ink([1, 2]) == {}
