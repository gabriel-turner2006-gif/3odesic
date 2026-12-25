import asyncio
import json
import math

import numpy as np
import pytest

from threo.kernel import Kernel, analyze, split_source


class Harness:
    """Drives a Kernel the way the web app does and keeps the latest result per cell."""

    def __init__(self, seed=1):
        self.results = {}
        self.ops = []
        self.k = Kernel(self._emit, capture_stdout=True, seed=seed)
        self.cells = []

    def _emit(self, text, bufs):
        msg = json.loads(text)
        self.results.update(msg["results"])
        self.ops.extend(msg["ops"])
        self.bufs = bufs

    async def sync(self, *codes, origin="typing", ids=None):
        ids = ids or [f"c{i}" for i in range(len(codes))]
        self.cells = [{"id": i, "code": c} for i, c in zip(ids, codes)]
        await self.k.handle({"type": "sync", "cells": self.cells, "origin": origin})

    async def edit(self, cid, code):
        for c in self.cells:
            if c["id"] == cid:
                c["code"] = code
        await self.k.handle({"type": "sync", "cells": self.cells, "origin": "typing"})

    def r(self, cid):
        return self.results[cid]

    def runs(self, cid):
        return self.results[cid]["runCount"]

    def value(self, name):
        return self.k.g[name]


def run(coro):
    return asyncio.run(coro)


def test_analyze_defs_and_refs():
    a = analyze("X = threo.unirandom(100, 0, 1)")
    assert a.defs == {"X"} and a.refs == {"threo"} and a.display_name == "X"
    assert analyze("threo.plot(lambda x: a * x**2)").refs == {"threo", "a"}
    a = analyze("D = mean([sort(distance(P[i], P))[1] for i in range(len(P))])")
    assert a.defs == {"D"} and "i" not in a.defs and "P" in a.refs and "i" not in a.refs
    a = analyze("P[0] = (1, 2)\nP.append((3, 4))\nQ.x = 3")
    assert a.defs == set() and {"P", "Q"} <= a.refs
    a = analyze("def f(x):\n    return k * x\nclass A:\n    z = q")
    assert a.defs == {"f", "A"} and {"k", "q"} <= a.refs
    a = analyze("import numpy as np2\nfrom math import sin\nfor j in range(3):\n    s = j")
    assert a.defs == {"np2", "sin", "s"} and a.scratch == {"j"}
    assert analyze("@threo.loop\ndef step(dt):\n    global t\n    t += dt").refs >= {"t"}
    with pytest.raises(SyntaxError):
        analyze("x = (")
    with pytest.raises(SyntaxError):
        analyze("return 5")  # compile-time errors count as syntax errors


def test_analyze_top_level_await():
    # Python 3.14's symtable rejects top-level await, which cells use (await threo.frame()).
    # A cell must get the same analysis as the same code without async.
    cells = [
        ("for i in range(3):\n    P[i] = (i, k)\n    await threo.frame()\ndone = True",
         "for i in range(3):\n    P[i] = (i, k)\n    threo.frame()\ndone = True"),
        ("v = await threo.sleep(dt)", "v = threo.sleep(dt)"),
        ("async for y in gen():\n    total = y + c\nasync with lock() as m:\n    w = m",
         "for y in gen():\n    total = y + c\nwith lock() as m:\n    w = m"),
        ("L = [y async for y in gen() if y > lo]\nM = [await f(x) for x in L]",
         "L = [y for y in gen() if y > lo]\nM = [f(x) for x in L]"),
    ]
    for code, plain in cells:
        a, b = analyze(code), analyze(plain)
        assert (a.defs, a.refs, a.scratch, a.display_name) == (b.defs, b.refs, b.scratch, b.display_name), code
    a = analyze(cells[0][0])
    assert a.defs == {"done"} and {"P", "k", "threo"} <= a.refs and a.scratch == {"i"}
    with pytest.raises(SyntaxError):
        analyze("def g():\n    await threo.frame()")  # still an error inside a plain function


def test_user_example_runs_and_reports_values():
    async def go():
        h = Harness()
        await h.sync(
            "X = threo.unirandom(100, 0, 1)",
            "Y = threo.unirandom(100, 0, 1)",
            "P = threo.pointarray(X, Y)\nthreo.plot(P)",
        )
        assert h.r("c0")["display"]["length"] == 100
        assert h.r("c0")["display"]["noun"] == "element list"
        assert h.r("c2")["status"] == "ok" and h.r("c2")["display"] is None
        assert h.r("c2")["plots"][0]["kind"] == "points"
        upserts = [o for o in h.ops if o["op"] == "upsert"]
        assert upserts[0]["obj"]["data"]["xs"] == {"$buf": 0, "dtype": "f64"}
        assert len(np.frombuffer(h.bufs[0])) == 100
        h.k.close()

    run(go())


def test_only_dependents_rerun_and_order_is_topological():
    async def go():
        h = Harness()
        # cell order deliberately not dependency order
        await h.sync("c = b + 1", "a = 1", "b = a * 10", "z = 99")
        assert h.value("c") == 11
        assert h.r("c0")["status"] == "ok"
        await h.edit("c1", "a = 2")
        assert h.value("c") == 21
        assert h.runs("c1") == 2 and h.runs("c2") == 2 and h.runs("c0") == 2
        assert h.runs("c3") == 1  # unrelated cell untouched
        h.k.close()

    run(go())


def test_syntax_error_keeps_last_good_result():
    async def go():
        h = Harness()
        await h.sync("a = 5", "b = a + 1")
        await h.edit("c0", "a = (")
        assert h.r("c0")["syntax"]["message"]
        assert h.value("b") == 6 and h.runs("c1") == 1
        await h.edit("c0", "a = 7")
        assert h.r("c0")["syntax"] is None and h.value("b") == 8
        h.k.close()

    run(go())


def test_errors_block_dependents_and_recover():
    async def go():
        h = Harness()
        await h.sync("a = 1 / 0", "b = a + 1")
        assert h.r("c0")["status"] == "error"
        assert h.r("c0")["error"]["type"] == "ZeroDivisionError"
        assert h.r("c0")["error"]["line"] == 1
        assert h.r("c1")["status"] == "waiting" and h.r("c1")["waiting"] == [1]
        await h.edit("c0", "a = 1")
        assert h.r("c1")["status"] == "ok" and h.value("b") == 2
        h.k.close()

    run(go())


def test_duplicate_definitions_and_cycles():
    async def go():
        h = Harness()
        await h.sync("x = 1", "x = 2", "y = x")
        assert h.r("c0")["status"] == "error" and "more than one cell" in h.r("c0")["error"]["message"]
        assert h.r("c1")["status"] == "error"
        assert h.r("c2")["status"] == "waiting"
        await h.edit("c1", "w = 2")
        assert h.r("c0")["status"] == "ok" and h.value("y") == 1
        await h.sync("p = q + 1", "q = p + 1")
        assert "circular" in h.r("c0")["error"]["message"]
        h.k.close()

    run(go())


def test_deleting_a_cell_removes_its_names_and_plots():
    async def go():
        h = Harness()
        await h.sync("a = threo.point(1, 2)\nthreo.plot(a)", "b = a.x")
        assert h.value("b") == 1
        await h.k.handle({"type": "sync", "cells": [{"id": "c1", "code": "b = a.x"}], "origin": "typing"})
        assert "a" not in h.k.g
        assert h.r("c1")["status"] == "error" and h.r("c1")["error"]["type"] == "NameError"
        assert any(o == {"op": "remove", "id": "c0:1"} for o in h.ops)
        h.k.close()

    run(go())


def test_random_is_stable_per_cell_until_reroll():
    async def go():
        h = Harness(seed=7)
        await h.sync("X = threo.unirandom(5)", "Y = threo.unirandom(5)", "n = 1")
        X1, Y1 = h.value("X").copy(), h.value("Y").copy()
        assert not np.array_equal(X1, Y1)  # different cells, different numbers
        await h.edit("c2", "n = 2")
        await h.edit("c0", "X = threo.unirandom(5)   # edited")
        assert np.array_equal(h.value("X"), X1)  # same cell id + call index → same numbers
        await h.k.handle({"type": "reroll", "seed": 8})
        assert not np.array_equal(h.value("X"), X1)
        h.k.close()

    run(go())


def test_drag_mutates_live_object_and_reruns_dependents_only():
    async def go():
        h = Harness()
        await h.sync(
            "X = threo.unirandom(10, 0, 1)",
            "P = threo.pointarray(X, X)\nthreo.plot(P)",
            "D = threo.mean([threo.sort(threo.distance(P[i], P))[1] for i in range(len(P))])",
        )
        d0 = h.value("D")
        await h.k.handle({"type": "drag", "id": "c1:1", "index": 0, "x": 50, "y": 50})
        assert h.value("P")[0] == (50, 50)
        assert h.value("D") != d0
        assert h.runs("c0") == 1 and h.runs("c1") == 1 and h.runs("c2") == 2
        h.k.close()

    run(go())


def test_a_dragged_object_shows_its_new_value_in_its_own_cell():
    async def go():
        h = Harness()
        await h.sync("A = threo.pointarray([(0, 0), (1, 1)])", "threo.plot(A)")
        await h.k.handle({"type": "drag", "id": "c1:1", "index": 0, "x": 5, "y": 5})
        assert h.r("c0")["display"]["items"][0] == "(5, 5)" and h.runs("c0") == 1
        h.k.close()

    run(go())


def test_drag_respects_axis_constraint_and_on_drag_handlers():
    async def go():
        h = Harness()
        await h.sync(
            "A = threo.point(1, 1)\nthreo.plot(A, drag='x')",
            "log = []\n@threo.on_drag(A)\ndef moved(i, x, y):\n    log.append(round(x))",
        )
        await h.k.handle({"type": "drag", "id": "c0:1", "index": 0, "x": 4.2, "y": 9})
        assert (h.value("A").x, h.value("A").y) == (4.2, 1)
        assert h.value("log") == [4]
        h.k.close()

    run(go())


def test_widgets_slider_and_button():
    async def go():
        h = Harness()
        await h.sync(
            "a = threo.slider(0, 10, value=2)",
            "y = a * 3",
            "count = threo.state(0)\nthreo.button('add', lambda: setattr(count, 'value', count.value + 1))",
            "shown = count.value",
        )
        assert h.value("y") == 6
        w = h.r("c0")["widgets"][0]
        assert w["kind"] == "slider" and w["label"] == "a" and w["value"] == 2
        await h.k.handle({"type": "widget", "id": w["id"], "value": 5})
        assert h.value("y") == 15 and h.r("c0")["widgets"][0]["value"] == 5
        # the slider keeps its position when its own cell re-runs
        await h.edit("c0", "a = threo.slider(0, 10, value=2)  # comment")
        assert h.value("y") == 15
        b = h.r("c2")["widgets"][0]
        await h.k.handle({"type": "widget", "id": b["id"]})
        assert h.value("shown") == 1
        h.k.close()

    run(go())


def test_rebinding_a_global_from_a_callback_triggers_dependents():
    async def go():
        h = Harness()
        await h.sync(
            "t = 0",
            "def bump():\n    global t\n    t += 1\nthreo.button('bump', bump)",
            "double = t * 2",
        )
        b = h.r("c1")["widgets"][0]
        await h.k.handle({"type": "widget", "id": b["id"]})
        await h.k.handle({"type": "widget", "id": b["id"]})
        assert h.value("t") == 2 and h.value("double") == 4
        assert h.runs("c0") == 1  # the defining cell did not reset t
        h.k.close()

    run(go())


def test_loops_animate_and_stop_with_their_cell():
    async def go():
        h = Harness()
        await h.sync(
            "ball = threo.point(0, 0)\nthreo.plot(ball)",
            "@threo.loop(fps=120)\ndef step(dt):\n    ball.x += 1",
            "where = ball.x",
        )
        assert h.r("c1")["loops"][0]["running"] is True
        assert h.r("c1")["active"] is False  # a loop is shown as a loop, not as a running cell
        assert h.k._active_count() == 1
        await asyncio.sleep(0.15)
        assert h.value("ball").x > 3
        assert h.value("where") == h.value("ball").x  # dependents follow the mutation
        await h.edit("c1", "pass")  # editing the cell stops its loop
        x = h.value("ball").x
        await asyncio.sleep(0.05)
        assert h.value("ball").x == x
        h.k.close()

    run(go())


def test_loop_pause_and_stop_all():
    async def go():
        h = Harness()
        await h.sync("n = threo.state(0)", "@threo.loop(fps=200)\ndef tick():\n    n.value += 1")
        lid = h.r("c1")["loops"][0]["id"]
        await h.k.handle({"type": "loop", "id": lid, "running": False})
        await asyncio.sleep(0.02)
        v = h.value("n").value
        await asyncio.sleep(0.05)
        assert h.value("n").value == v
        await h.k.handle({"type": "loop", "id": lid, "running": True})
        await asyncio.sleep(0.05)
        assert h.value("n").value > v
        await h.k.handle({"type": "stop"})
        assert h.r("c1")["loops"][0]["running"] is False
        h.k.close()

    run(go())


def test_async_cells_redraw_each_frame_then_release_dependents():
    async def go():
        h = Harness()
        await h.sync(
            "P = threo.pointarray([0, 0, 0], [0, 0, 0])\nthreo.plot(P)",
            "for i in range(3):\n    P[i] = (i, i)\n    await threo.frame()\ndone = True",
            "after = done",
        )
        assert h.r("c1")["status"] == "running"
        await asyncio.sleep(0.2)
        assert h.r("c1")["status"] == "ok"
        assert h.value("after") is True
        assert h.value("P").tolist() == [(0, 0), (1, 1), (2, 2)]
        h.k.close()

    run(go())


def test_print_output_is_captured_per_cell():
    async def go():
        h = Harness()
        await h.sync("print('hello')", "x = 1")
        assert h.r("c0")["stdout"] == "hello\n"
        h.k.close()

    run(go())


def test_keyboard_interrupt_marks_timeout_and_stales_the_rest():
    async def go():
        h = Harness()
        await h.sync("a = 1", "raise KeyboardInterrupt", "b = 2")
        assert h.r("c1")["status"] == "timeout"
        assert h.r("c2")["status"] == "waiting"
        await h.edit("c1", "c = 3")
        assert h.r("c2")["status"] == "ok"
        h.k.close()

    run(go())


def test_viewport_change_resamples_functions():
    async def go():
        h = Harness()
        await h.sync("threo.plot(lambda x: x**2)")
        n = len(h.ops)
        await h.k.handle({"type": "viewport", "xmin": 0, "xmax": 1, "ymin": 0, "ymax": 1, "width": 300, "height": 300})
        assert len(h.ops) == n + 1 and h.ops[-1]["op"] == "upsert"
        h.k.close()

    run(go())


def test_threo_viewport_setting_only_emits_on_change():
    async def go():
        h = Harness()
        await h.sync("threo.viewport(-1, 1, -1, 1)", "x = 1")
        settings = [o for o in h.ops if o["op"] == "settings"]
        assert settings[-1]["settings"]["viewport"] == [-1, 1, -1, 1]
        await h.k.handle({"type": "run", "ids": ["c0"]})
        assert len([o for o in h.ops if o["op"] == "settings"]) == len(settings)
        h.k.close()

    run(go())


def test_calls_export_order_split_and_manifest():
    async def go():
        h = Harness()
        await h.sync("c = b + 1", "a = 1", "b = a", "def f(x):\n    return x")
        out = json.loads(await h.k.handle({"type": "call", "fn": "export_order"}))
        assert out["order"] == ["c1", "c2", "c0", "c3"]
        assert out["fns"] == {"c3": ["f"]}
        manifest = json.loads(await h.k.handle({"type": "call", "fn": "manifest"}))
        names = {m["name"] for m in manifest}
        assert {"unirandom", "pointarray", "plot", "regress"} <= names
        h.k.close()

    run(go())


def test_split_source():
    code = "import threo\n\n# %% cell\nX = 1\n\n# %%\nY = X + 1\n"
    assert split_source(code) == ["# %% cell\nX = 1", "# %%\nY = X + 1"]
    plain = "import threo\nX = 1\n\n# a comment\n@dec\ndef f():\n    return 2\n"
    assert split_source(plain) == ["X = 1", "# a comment\n@dec\ndef f():\n    return 2"]
    exported = (
        "# My graph\n# Exported from 3odesic. Run it with:  pip install threo\n"
        "# (cells are listed in dependency order so the script runs top to bottom)\n"
        "import math\n\nimport numpy as np\nimport threo\n\n"
        "# functions are wrapped in threo.fn so math on them works\n\n"
        "# %% cell 1\ndef f(x):\n    return x + 1\nf = threo.fn(f)\n\n# %% cell 2\nthreo.plot(f**2)\n"
    )
    assert split_source(exported) == ["# %% cell 1\ndef f(x):\n    return x + 1", "# %% cell 2\nthreo.plot(f**2)"]


def test_sync_with_a_new_seed_rerolls_everything():
    async def go():
        h = Harness(seed=3)
        await h.sync("X = threo.unirandom(3)", "z = 1")
        x1 = h.value("X").copy()
        await h.k.handle({"type": "sync", "cells": h.cells, "origin": "explicit", "seed": 4})
        assert not np.array_equal(h.value("X"), x1)
        assert h.runs("c1") == 2
        h.k.close()

    run(go())


KMEANS = [
    "C = [(0.2, 0.8), (0.8, 0.8), (0.5, 0.5)]\n"
    "P = threo.pointarray([])\n"
    "for cx, cy in C:\n"
    "    P.extend(threo.pointarray(threo.normrandom(30, cx, 0.04), threo.normrandom(30, cy, 0.04)))",
    "k = 3\nM = threo.pointarray(threo.unirandom(k, 0, 1), threo.unirandom(k, 0, 1))\nthreo.plot(M)",
    "labels = threo.nearest(P, M)",
    "@threo.loop(fps=200, autoplay=False)\n"
    "def kmeans():\n"
    "    moved = 0.0\n"
    "    for j in range(k):\n"
    "        group = P[labels == j]\n"
    "        if len(group):\n"
    "            c = threo.mean(group)\n"
    "            moved += threo.distance(c, M[j])\n"
    "            M[j] = c\n"
    "    return moved > 1e-12",
    "energy = threo.total(threo.distance(P, M[labels]) ** 2)",
]


def test_loop_starts_paused_steps_and_stops_itself_when_done():
    async def go():
        h = Harness(seed=5)
        await h.sync(*KMEANS)
        lp = h.r("c3")["loops"][0]
        assert lp["running"] is False and lp["frame"] == 0
        assert h.k._active_count() == 0
        e0 = h.value("energy")
        await h.k.handle({"type": "loop", "id": lp["id"], "action": "step"})
        assert h.r("c3")["loops"][0]["frame"] == 1
        assert h.value("energy") < e0  # labels and energy followed the moved centers
        await h.k.handle({"type": "loop", "id": lp["id"], "running": True})
        for _ in range(100):
            await asyncio.sleep(0.01)
            if h.r("c3")["loops"][0]["finished"]:
                break
        info = h.r("c3")["loops"][0]
        assert info["finished"] is True and info["running"] is False  # converged: returned False
        assert h.runs("c0") == 1  # the data was never regenerated
        h.k.close()

    run(go())


def test_loop_reset_restores_the_starting_state():
    async def go():
        h = Harness(seed=5)
        await h.sync(*KMEANS)
        lid = h.r("c3")["loops"][0]["id"]
        m0 = h.value("M")._data.copy()
        e0 = h.value("energy")
        for _ in range(3):
            await h.k.handle({"type": "loop", "id": lid, "action": "step"})
        assert not np.allclose(h.value("M")._data, m0)
        await h.k.handle({"type": "loop", "id": lid, "action": "reset"})
        assert np.allclose(h.value("M")._data, m0)
        assert h.value("energy") == e0
        info = h.r("c3")["loops"][0]
        assert info["frame"] == 0 and info["running"] is False
        h.k.close()

    run(go())


def test_loop_variables_are_scratch_names():
    a = analyze("for j in range(3):\n    total = j")
    assert a.defs == {"total"} and a.scratch == {"j"} and "j" not in a.refs
    assert analyze("for cx, cy in C:\n    pass").scratch == {"cx", "cy"}
    assert analyze("j = 0\nfor j in range(3):\n    pass").defs == {"j"}  # also assigned: a real def

    async def go():
        h = Harness()
        await h.sync("for j in range(3):\n    pass\nA = j", "for j in range(5):\n    pass\nB = j")
        assert h.r("c0")["status"] == "ok" and h.r("c1")["status"] == "ok"
        assert (h.value("A"), h.value("B")) == (2, 4)
        # ...but a loop variable may not overwrite another cell's variable
        await h.sync("i = 10", "for i in range(3):\n    pass")
        assert h.r("c0")["status"] == "error" and "more than one cell" in h.r("c1")["error"]["message"]
        h.k.close()

    run(go())


def test_top_level_functions_combine_like_math():
    async def go():
        h = Harness()
        await h.sync(
            "def func(x):\n    a = np.pi\n    return threo.arccot(a * x**2)",
            "sq = lambda x: x * x",
            "threo.plot(func**2, color='red')\nthreo.plot(2 * func + sq)",
            "@threo.fn\ndef g(x):\n    return x\nv = (g @ sq)(3)",
            "def h(x):\n    return x\nh2 = h",
        )
        for c in ("c0", "c1", "c2", "c3", "c4"):
            assert h.r(c)["status"] == "ok", h.r(c)
        assert [p["kind"] for p in h.r("c2")["plots"]] == ["fn", "fn"]
        assert h.value("v") == 9
        assert h.value("func")(1.0) == pytest.approx(math.atan(1 / math.pi))
        assert h.value("h2") is h.value("h")  # the alias points at the same (wrapped) function
        h.k.close()

    run(go())


def test_imports_are_found_and_loaded_ahead_of_running():
    from threo.kernel import imported_modules, preimport

    code = (
        "import json, xml.dom\nfrom fractions import Fraction\nfrom os import path as p\n"
        "def f():\n    import zipfile\n"
    )
    assert imported_modules(code) == ["json", "xml.dom", "fractions", "fractions.Fraction", "os", "os.path", "zipfile"]
    assert imported_modules("import (") == [] and imported_modules("from . import x") == []
    import sys

    sys.modules.pop("zipfile", None)
    seen: list[str] = []
    assert "zipfile" in preimport(code, seen.append) and "zipfile" in sys.modules
    assert "fractions.Fraction" not in seen  # a class, not a module: not announced or imported
    assert preimport("import no_such_module_3o") == []  # the cell reports it when it runs
