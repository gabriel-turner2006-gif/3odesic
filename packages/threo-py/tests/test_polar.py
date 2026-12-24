import math

import numpy as np
import pytest
from test_kernel import Harness, run

import threo
from threo import _polar as PO
from threo._runtime import RT
from threo.kernel import _constrain_polar


def live(xmin=-5.0, xmax=5.0, ymin=-3.75, ymax=3.75, w=1000, h=750):
    """Sample as the app does: for this viewport, not for a static page."""
    RT.static = False
    RT.set_viewport(xmin, xmax, ymin, ymax, w, h)


def data(handle):
    return handle.to_protocol()["data"]


def finite_xy(d):
    xs, ys = np.asarray(d["xs"]), np.asarray(d["ys"])
    ok = np.isfinite(xs) & np.isfinite(ys)
    return xs[ok], ys[ok]


def runs(d):
    """The unbroken pieces of a polyline."""
    xs, ys = np.asarray(d["xs"]), np.asarray(d["ys"])
    cuts = np.nonzero(~np.isfinite(xs))[0]
    return [(a, b) for a, b in zip(np.split(xs, cuts), np.split(ys, cuts)) if len(a)]


# --------------------------------------------------------------------------------------------
# Points


def test_polarpoint_and_polar_coordinates_of_points():
    P = threo.polarpoint(2, math.pi / 3)
    assert (round(P.x, 9), round(P.y, 9)) == (1, round(math.sqrt(3), 9))
    assert P.r == pytest.approx(2) and P.theta == pytest.approx(math.pi / 3)
    P.r = 3
    assert P.r == pytest.approx(3) and P.theta == pytest.approx(math.pi / 3)
    P.theta = math.pi
    assert (P.x, P.y) == pytest.approx((-3, 0)) and P.r == pytest.approx(3)
    A = threo.polarpoint([1, 2, 3], math.pi / 2)
    assert isinstance(A, threo.PointArray) and len(A) == 3
    assert A.r == pytest.approx([1, 2, 3]) and A.theta == pytest.approx([math.pi / 2] * 3)
    A.theta = 0
    assert A.x == pytest.approx([1, 2, 3]) and A.y == pytest.approx([0, 0, 0])
    A.r = [5, 5, 5]
    assert A.x == pytest.approx([5, 5, 5])
    A[1].r = 2  # a live view keeps its angle
    assert A.tolist()[1] == pytest.approx((2, 0))
    assert threo.polarpoint(threo.slider(0, 5, value=2), 0).x == 2


def test_drag_along_a_ray_or_around_a_circle():
    assert _constrain_polar("r", 3, 4, 10, 0) == pytest.approx((3.6, 4.8))  # projected onto the ray's line
    assert _constrain_polar("theta", 3, 4, 0, 1) == pytest.approx((0, 5))  # back onto the circle r = 5
    assert _constrain_polar("xy", 3, 4, 1, 2) == (1, 2)
    with pytest.raises(ValueError, match="drag must be"):
        threo.plot(threo.point(1, 1), drag="sideways")
    assert threo.plot(threo.point(1, 1), drag="θ").to_protocol()["style"]["drag"] == "theta"


def test_kernel_keeps_a_dragged_polar_point_on_its_circle():
    async def go():
        h = Harness()
        await h.sync('P = threo.polarpoint(2, 0)\nthreo.plot(P, drag="theta")', "P.r, P.theta")
        await h.k.handle({"type": "drag", "id": "c0:1", "index": 0, "x": 0.0, "y": 7.0})
        P = h.value("P")
        assert P.r == pytest.approx(2) and P.theta == pytest.approx(math.pi / 2)
        assert h.r("c1")["display"]["items"] == ["2", "1.5708"]  # P.r, P.theta follow the drag
        h.k.close()

    run(go())


# --------------------------------------------------------------------------------------------
# What plot reads as polar


def test_argument_names_make_a_function_polar():
    live()

    def r(theta):
        return 1 + np.cos(theta)

    f = threo.fn(r)
    assert threo.plot(r).kind == "polyline"  # r = 1 + cos θ, a cardioid
    assert threo.plot(f**2).kind == "polyline"  # math on it keeps the argument name
    assert threo.plot(lambda θ: θ).kind == "polyline"
    assert threo.plot(lambda t: t).kind == "fn"  # t alone is still y = f(x)
    assert threo.plot(lambda x, y: x < y).kind == "region"
    assert threo.plot(lambda r, theta: r < 2).kind == "region"
    assert threo.plot(lambda theta, r: r < 2).kind == "region"
    assert threo.plot(lambda r, th: r == 1).kind == "polyline"
    assert threo.plot(lambda r, t: r - t).kind == "polyline"
    xs, ys = finite_xy(data(threo.plot(r)))
    th = np.arctan2(ys, xs)
    assert np.hypot(xs, ys) == pytest.approx(1 + np.cos(th), abs=1e-9)


def test_polar_ranges_are_checked():
    with pytest.raises(ValueError, match="start < end"):
        threo.polar(lambda th: th, theta=(1, 0))
    with pytest.raises(ValueError, match="turns"):
        threo.polar(lambda th: th, theta=(0, 1000 * math.pi))
    assert "polar" in repr(threo.polar(lambda r, th: r == th))


# --------------------------------------------------------------------------------------------
# Curves r = f(θ)


def test_a_curve_breaks_where_it_jumps_and_nowhere_else():
    live()
    d = data(threo.plot(threo.polar(lambda th: 1 / np.cos(th))))  # the line x = 1
    for xs, ys in runs(d):
        visible = (np.abs(ys) < 20)
        assert np.all(np.abs(xs[visible] - 1) < 1e-6)
        assert np.all(np.abs(np.diff(ys[visible])) < 1)  # no stroke across the screen
    assert len(runs(threo.plot(lambda theta: 1 + np.cos(theta)).to_protocol()["data"])) == 1


def test_a_spiral_keeps_every_turn_of_its_range():
    live()
    xs, ys = finite_xy(data(threo.plot(threo.polar(lambda th: th / 4, theta=(0, 6 * math.pi)))))
    assert np.hypot(xs, ys).max() == pytest.approx(6 * math.pi / 4, rel=1e-3)


def test_curves_stay_smooth_zoomed_in_far_from_the_origin():
    live(99.9, 100.1, -0.075, 0.075)
    d = data(threo.plot(lambda theta: 100 + 0 * theta))
    pixel = 0.2 / 1000
    steps = [np.hypot(np.diff(xs), np.diff(ys)).max() for xs, ys in runs(d) if len(xs) > 1]
    assert steps and max(steps) < 3 * pixel
    xs, ys = finite_xy(d)
    assert len(xs) < 20_000


# --------------------------------------------------------------------------------------------
# Equations in r and θ


def test_equations_trace_their_curves_with_negative_r_like_a_textbook():
    live()
    xs, ys = finite_xy(data(threo.plot(lambda r, th: r == 2 * np.cos(2 * th))))
    rr, th = np.hypot(xs, ys), np.arctan2(ys, xs)
    assert np.abs(rr - np.abs(2 * np.cos(2 * th)))[rr > 0.05].max() < 1e-6
    # four petals: the ones along the y-axis come from negative r
    for direction in (0, math.pi / 2, math.pi, -math.pi / 2):
        near = np.abs(np.remainder(th - direction + math.pi, 2 * math.pi) - math.pi) < 0.1
        assert rr[near].max() > 1.9

    xs, ys = finite_xy(data(threo.plot(lambda r, th: r**2 == 4 * np.cos(2 * th))))
    rr, th = np.hypot(xs, ys), np.arctan2(ys, xs)
    assert np.abs(rr**2 - 4 * np.cos(2 * th))[rr > 0.05].max() < 1e-6
    assert xs.min() < -1.99 and xs.max() > 1.99


def test_poles_are_not_drawn_as_lines():
    live()
    xs, ys = finite_xy(data(threo.plot(lambda r, theta: r == 1 / np.cos(theta))))
    assert len(xs) > 100 and np.abs(xs - 1).max() < 1e-6


def test_an_equation_follows_a_long_theta_range():
    live()
    eq = threo.polar(lambda r, th: r == th / 4, theta=(0, 6 * math.pi))
    xs, ys = finite_xy(data(threo.plot(eq)))
    rr = np.hypot(xs, ys)
    assert rr.max() == pytest.approx(6 * math.pi / 4, rel=0.02)
    one_turn = finite_xy(data(threo.plot(lambda r, th: r == th / 4)))
    assert np.hypot(*one_turn).max() == pytest.approx(2 * math.pi / 4, rel=0.02)


def test_an_equation_zoomed_in_far_from_the_origin_is_exact():
    live(99.9, 100.1, -0.075, 0.075)
    xs, ys = finite_xy(data(threo.plot(lambda r, theta: r == 100)))
    assert len(xs) > 20 and np.abs(np.hypot(xs, ys) - 100).max() < 1e-9


# --------------------------------------------------------------------------------------------
# Regions in r and θ


def field_at(pred, theta=(0, 2 * math.pi)):
    f = PO.region_field(pred, theta)
    return lambda x, y: float(f(np.array([x]), np.array([y]))[0])


def test_a_polar_region_is_inside_its_boundary_with_no_seam():
    inside = field_at(lambda r, th: r < 1 + np.cos(th))
    assert inside(1.5, 0.0) > 0 and inside(1.5, 1e-9) > 0 and inside(1.5, -1e-9) > 0  # across θ = 0
    assert inside(0.3, 0.3) > 0 and inside(-0.15, 0.26) > 0  # r = 0.3 at θ = 2π/3, where the edge is r = 0.5
    assert inside(-0.3, 0.05) < 0  # near the cusp at the origin
    assert inside(-1.5, 0.1) < 0 and inside(2.5, 0) < 0
    # the margin crosses zero on the boundary, so the edge is traced exactly
    assert abs(inside(2.0, 0.0)) < 1e-9
    live()
    vals = np.asarray(data(threo.plot(lambda r, theta: r < 1 + np.cos(theta)))["values"])
    assert 0 < (vals > 0.5).mean() < 0.2


def test_a_region_over_several_turns_uses_every_turn():
    one = field_at(lambda r, th: r < th, (0, 2 * math.pi))
    two = field_at(lambda r, th: r < th, (0, 4 * math.pi))
    x, y = 5 * math.cos(0.5), 5 * math.sin(0.5)  # r = 5 at θ = 0.5: inside only on the second turn
    assert one(x, y) < 0 and two(x, y) > 0
    # a range of less than a turn is cut off at its edge rays
    quarter = field_at(lambda r, th: r < 2, (0, math.pi / 2))
    assert quarter(1, 1) > 0 and quarter(-1, 1) < 0 and quarter(1, -0.1) < 0


def test_regions_work_for_functions_numpy_cant_vectorise():
    inside = field_at(lambda r, th: r < 1 + math.cos(th))  # math.cos needs one number at a time
    assert inside(1.5, 0.1) > 0 and inside(-1.5, 0.1) < 0


def test_grid_can_be_polar():
    threo.grid(polar=True)
    assert RT.settings["polar"] is True and RT.settings["grid"] is True
    threo.grid()
    assert RT.settings["polar"] is False
