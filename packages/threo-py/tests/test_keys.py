from test_kernel import Harness, run

import threo
from threo._runtime import RT
from threo.dynamics import key_name


def test_key_names():
    assert [key_name(k) for k in ("ArrowLeft", " ", "A", "Enter", "esc", "Return", "x")] == \
        ["left", "space", "a", "enter", "escape", "enter", "x"]


def test_keys_call_handlers_and_are_held_until_released():
    async def go():
        RT.keys.clear()
        h = Harness()
        await h.sync(
            "jumps = threo.state(0)\n\n@threo.on_key('space')\ndef jump():\n    jumps.value += 1",
            "seen = threo.state('')\n\n@threo.on_key\ndef any_key(key):\n    seen.value += key[0]",
            "n = jumps.value",
            "last = seen.value",
        )
        await h.k.handle({"type": "key", "key": " ", "down": True})
        assert h.value("n") == 1 and h.value("last") == "s"
        assert threo.keydown("space") and not threo.keydown("left")
        await h.k.handle({"type": "key", "key": "ArrowLeft", "down": True})
        assert h.value("n") == 1 and h.value("last") == "sl"  # only the any-key handler
        assert threo.keydown("left") and threo.keydown("ArrowLeft")
        await h.k.handle({"type": "key", "key": " ", "down": False})
        assert not threo.keydown("space") and threo.keydown("left")
        await h.k.handle({"type": "key", "all": True})  # the graph lost focus
        assert not threo.keydown("left")
        assert h.runs("c0") == 1 and h.runs("c1") == 1  # handlers' own cells don't re-run

    run(go())
