import numpy as np
import pytest
from test_kernel import Harness, run

import threo
from threo._encode import encode_with_buffers, to_jsonable


def test_floats_greys_and_bytes_become_rgba():
    im = threo.image([[0.0, 1.0], [0.5, np.nan]])
    px = im.pixels
    assert px.shape == (2, 2, 4) and px.dtype == np.uint8
    assert px[0, 0].tolist() == [0, 0, 0, 255]
    assert px[0, 1].tolist() == [255, 255, 255, 255]
    assert px[1, 0].tolist() == [128, 128, 128, 255]
    assert px[1, 1].tolist() == [0, 0, 0, 0]  # NaN is see-through
    rgb = threo.image(np.full((3, 4, 3), 200, dtype=np.uint8))
    assert rgb.width == 4 and rgb.height == 3
    assert rgb.pixels[2, 3].tolist() == [200, 200, 200, 255]
    ints = threo.image(np.array([[[300, -5, 7, 128]]]))  # integers are 0–255, clipped
    assert ints.pixels[0, 0].tolist() == [255, 0, 7, 128]
    mask = threo.image(np.array([[True, False]]))
    assert mask.pixels[:, :, 0].tolist() == [[255, 0]]


def test_bad_pictures_say_what_is_wrong():
    with pytest.raises(ValueError, match="height × width"):
        threo.image(np.zeros((2, 2, 2)))
    with pytest.raises(ValueError, match="at least one pixel"):
        threo.image(np.zeros((0, 3)))
    with pytest.raises(TypeError, match="array of numbers"):
        threo.image([["a", None]])
    with pytest.raises(ValueError, match="xmin < xmax"):
        threo.image(np.zeros((2, 2)), extent=(1, 0, 0, 1))
    with pytest.raises(TypeError, match="four numbers"):
        threo.image(np.zeros((2, 2)), extent=(0, 1))


def test_extent_defaults_to_a_unit_a_pixel_and_follows_new_sizes():
    im = threo.image(np.zeros((3, 5)))
    assert im.extent == (0, 5, 0, 3)
    im.pixels = np.zeros((4, 8))
    assert im.extent == (0, 8, 0, 4)
    fixed = threo.image(np.zeros((3, 5)), extent=(-1, 1, -2, 2))
    fixed.pixels = np.zeros((10, 10))
    assert fixed.extent == (-1, 1, -2, 2)  # a chosen rectangle stays


def test_pixels_are_read_only_so_changes_go_through_assignment():
    im = threo.image(np.zeros((2, 2)))
    with pytest.raises(ValueError):
        im.pixels[0, 0] = 5
    v = im._version
    im.set(np.ones((2, 2)))
    assert im._version == v + 1 and im.pixels[0, 0, 0] == 255


def test_plotted_image_serializes_as_bytes():
    im = threo.image(np.zeros((2, 3, 3)), extent=(0, 6, 0, 4), smooth=True)
    h = threo.plot(im)
    obj = h.to_protocol()
    assert obj["kind"] == "image"
    d = obj["data"]
    assert (d["xmin"], d["xmax"], d["ymin"], d["ymax"], d["nx"], d["ny"], d["smooth"]) == (0, 6, 0, 4, 3, 2, True)
    assert d["rgba"].dtype == np.uint8 and d["rgba"].size == 2 * 3 * 4
    text, bufs = encode_with_buffers(obj)
    assert '"dtype":"u8"' in text and len(bufs[0]) == 24
    assert to_jsonable(d["rgba"])[:4] == [0, 0, 0, 255]  # whole numbers in a snapshot


def test_an_image_takes_no_colour_from_the_palette():
    a = threo.plot(threo.image(np.zeros((1, 1))))
    b = threo.plot(threo.point(0, 0))
    assert a.color == "#262626" and b.color == threo.COLORS[0]


def test_the_view_fits_an_image():
    threo.plot(threo.image(np.zeros((2, 2)), extent=(10, 20, 30, 40)))
    vp = threo.scene()["settings"]["viewport"]
    assert vp[0] < 10 and vp[1] > 20 and vp[2] < 30 and vp[3] > 40


def test_a_loop_that_changes_the_picture_sends_it_again_without_rerunning_cells():
    async def go():
        h = Harness()
        await h.sync(
            "img = threo.image(np.zeros((2, 2)))\nthreo.plot(img)",
            "n = 0\n@threo.loop(fps=30)\ndef play():\n    global n\n    n += 1\n"
            "    img.pixels = np.full((2, 2), n / 10)",
        )
        before = h.runs("c0")
        h.ops.clear()
        lp = next(iter(h.k.loops.values()))
        h.k._tick(lp, 1 / 30)
        await h.k._propagate("loop")
        h.k._emit_update()
        ups = [op for op in h.ops if op["op"] == "upsert" and op["obj"]["kind"] == "image"]
        assert len(ups) == 1
        assert h.runs("c0") == before
        h.k.close()

    run(go())
