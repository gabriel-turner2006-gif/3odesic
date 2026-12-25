import json
import math

import numpy as np
import pytest

import threo
from threo._encode import encode_with_buffers, to_jsonable
from threo._runtime import RT


def kinds():
    return [o["kind"] for o in threo.scene()["objects"]]


def test_plot_classifies_everything():
    threo.plot(threo.pointarray([0, 1], [0, 1]))
    threo.plot((1, 2))
    threo.plot([0, 1, 2], [3, 4, 5])
    threo.plot(lambda x: x**2)
    threo.plot(threo.segment((0, 0), (1, 1)))
    threo.plot(threo.line((0, 0), (1, 1)))
    threo.plot(threo.vector((1, 1)))
    threo.plot(threo.polygon([(0, 0), (1, 0), (0, 1)]))
    threo.plot(threo.circle((0, 0), 1))
    threo.plot(threo.curve(np.cos, np.sin, (0, 6.3)))
    threo.plot(threo.polar(lambda t: 1 + np.cos(t)))
    threo.plot(threo.implicit(lambda x, y: x**2 + y**2 - 1))
    threo.plot(threo.inequality(lambda x, y: y > x))
    threo.plot(threo.label("hi", (1, 1)))
    threo.plot(threo.histogram([1, 2, 2, 3, 3, 3], width=1))
    threo.plot(threo.normaldist())
    threo.plot(threo.binomialdist(5, 0.5))
    threo.plot(threo.linreg([0, 1, 2], [0, 1, 2]))
    threo.plot(threo.xfunc(lambda y: y**2))
    assert kinds() == [
        "points", "points", "points", "fn", "line", "line", "vector", "polygon", "circle",
        "polyline", "polyline", "implicit", "region", "label", "bars", "fn", "bars", "fn", "fn",
    ]


def test_plot_rejects_bare_numbers_helpfully():
    with pytest.raises(TypeError, match="pair it"):
        threo.plot([1, 2, 3])


def test_points_are_draggable_by_default_but_snapshots_are_not():
    a = threo.plot(threo.point(1, 2))
    b = threo.plot((1, 2))
    assert a.draggable and not b.draggable
    c = threo.plot(threo.point(0, 0), drag="x")
    assert c.drag == "x"


def test_handle_style_changes_rerender():
    P = threo.pointarray([0], [0])
    h = threo.plot(P, color="blue")
    assert h.color == "#2f6fbf"
    RT.scene.flush()
    assert RT.scene.flush() == []
    h.color = "orange"
    ops = RT.scene.flush()
    assert ops[0]["obj"]["style"]["color"] == "#f08a24"
    P[0] = (5, 5)  # mutating the source re-serializes too
    ops = RT.scene.flush()
    assert list(ops[0]["obj"]["data"]["xs"]) == [5]
    h.remove()
    assert RT.scene.flush() == [{"op": "remove", "id": h.id}]


def test_function_sampling_breaks_at_discontinuities():
    RT.set_viewport(-5, 5, -5, 5, 500, 500)
    h = threo.plot(np.tan)
    xs = h.to_protocol()["data"]["xs"]
    ys = h.to_protocol()["data"]["ys"]
    assert len(xs) == len(ys)
    # tan has asymptotes at ±π/2 and ±3π/2 within the sampled range: NaNs separate the branches
    assert np.isnan(ys).sum() >= 4
    h2 = threo.plot(lambda x: math.floor(x))  # scalar-only function falls back to a loop
    ys2 = h2.to_protocol()["data"]["ys"]
    assert np.isnan(ys2).sum() >= 9
    h3 = threo.plot(lambda x: 100 * x)  # steep but continuous: no breaks
    assert not np.isnan(h3.to_protocol()["data"]["ys"]).any()


def test_sampling_errors_are_recorded():
    h = threo.plot(lambda x: undefined_name * x)  # noqa: F821
    h.to_protocol()
    assert isinstance(h.errors.first, NameError)


def test_encode_with_buffers_round_trip():
    msg = {"a": np.array([1.0, np.nan, 3.0]), "b": [np.float64(2.5), float("inf")], "c": "x"}
    text, bufs = encode_with_buffers(msg)
    parsed = json.loads(text)
    assert parsed["a"] == {"$buf": 0, "dtype": "f64"}
    assert parsed["b"] == [2.5, None]
    arr = np.frombuffer(bufs[0], dtype="<f8")
    assert arr[0] == 1 and np.isnan(arr[1])
    assert to_jsonable(msg)["a"] == [1.0, None, 3.0]


def test_scene_snapshot_auto_viewport_and_settings():
    threo.plot(threo.pointarray([0, 1], [0, 1]))
    snap = threo.scene()
    assert snap["version"] == 1
    xmin, xmax, ymin, ymax = snap["settings"]["viewport"]
    assert xmin < 0 < 1 < xmax and ymin < 0 < 1 < ymax
    threo.viewport(-2, 2, -1, 1)
    assert threo.scene()["settings"]["viewport"] == [-2, 2, -1, 1]


def test_html_backend_writes_a_standalone_page(tmp_path):
    threo.plot(threo.pointarray([0, 1], [0, 1]))
    threo.plot(np.sin)
    path = threo.show(path=str(tmp_path / "g.html"), open_browser=False)
    html = open(path, encoding="utf-8").read()
    assert "ThreoRenderer.mountStatic" in html
    assert '<link rel="icon" href="data:image/svg+xml,' in html
    assert '"kind":"points"' in html and '"kind":"fn"' in html
    assert "</script" not in html.split("<script>", 2)[2].split("</script>")[0][-20:]



def test_static_page_icon_is_the_brand_mark():
    """The tab icon in threo's HTML pages is a copy of brand/mark.svg (when the repo is here)."""
    import pathlib
    import re
    from urllib.parse import unquote

    from threo.backends.html import _ICON

    mark = pathlib.Path(__file__).resolve().parents[3] / "brand" / "mark.svg"
    if not mark.exists():
        pytest.skip("not in the 3odesic repository")
    path = re.compile(r' d="([^"]+)"')
    assert path.search(unquote(_ICON))[1] == path.search(mark.read_text(encoding="utf-8"))[1]

def test_inequality_margins_give_smooth_edges():
    from threo._sampling import region_field

    X, Y = np.meshgrid(np.linspace(-2, 2, 5), np.linspace(-2, 2, 5))
    v = region_field(lambda x, y: y < x**2, X, Y)
    assert v[2, 2] == 0.5 + 0.0  # on the boundary at the origin: margin 0
    assert v[0, 2] == 0.5 + 2.0  # (0, -2): inside by 2
    both = region_field(lambda x, y: (y < x**2) & (x > 0), X, Y)
    assert both[0, 0] < 0.5 and both[0, 4] > 0.5
    plain = region_field(lambda x, y: bool(x > 0), X, Y)  # scalar-only predicate still works
    assert set(np.unique(plain)) <= {0.0, 1.0}


def test_list_of_live_points_plots_each_draggable():
    A, B = threo.point(0, 0), threo.point(1, 1)
    hs = threo.plot([A, B])
    assert len(hs) == 2 and all(h.draggable for h in hs) and hs[0].source is A


def test_connect_joins_points_and_follows_appends():
    path = threo.pointarray([(0, 0)])
    h = threo.plot(path, connect=True)
    assert h.kind == "polyline"
    path.append((1, 2))
    obj = threo.scene()["objects"][0]
    assert list(obj["data"]["xs"]) == [0, 1] and list(obj["data"]["ys"]) == [0, 2]
    assert threo.plot([1, 2, 3], [3, 1, 2], connect=True).kind == "polyline"
    assert threo.plot([(0, 0), (1, 1)], connect=True).kind == "polyline"


def test_nearest_assigns_each_point_to_its_closest_target():
    P = threo.pointarray([(0, 0), (0.9, 1), (5, 5)])
    M = threo.pointarray([(0, 0), (1, 1)])
    assert list(threo.nearest(P, M)) == [0, 1, 1]
    assert threo.nearest((0.2, 0.1), M) == 0


def test_functions_of_x_and_y_draw_curves_and_regions():
    from threo._sampling import equation_field, xy_kind

    assert xy_kind(lambda x, y: x**2 + 3 * y**4 == 2) == "equation"
    assert xy_kind(lambda x, y: y**2 - x**3 + x) == "expression"
    assert xy_kind(lambda x, y: (y < x**2) & (x > 0)) == "inequality"
    assert xy_kind(lambda x, y: math.hypot(x, y) < 1) == "inequality"  # scalar-only still works
    g = equation_field(lambda x, y: x**2 + 3 * y**4 == 2)
    assert np.allclose(g(np.array([1.0, 0.0]), np.array([0.0, 1.0])), [-1.0, 1.0])

    def E(x, y):  # an elliptic curve
        return y**2 - (x**3 - x + 1)

    threo.plot(lambda x, y: x**2 + 3 * y**4 == 2)
    threo.plot(E)
    threo.plot(lambda x, y: y < x**2)
    threo.plot(lambda x, a=2: a * x)  # one required argument: still y = f(x)
    threo.plot(threo.implicit(lambda x, y: x**2 + y**2 == 1))
    assert kinds() == ["implicit", "implicit", "region", "fn", "implicit"]
    curve = threo.scene()["objects"][0]["data"]
    vals = np.asarray(curve["values"]).reshape(curve["ny"], curve["nx"])
    assert vals.min() < 0 < vals.max()  # changes sign, so the contour is traced
