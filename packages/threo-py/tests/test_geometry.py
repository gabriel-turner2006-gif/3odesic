import math

import numpy as np
import pytest

import threo
from threo import Point, PointArray


def test_pointarray_from_lists_and_pairs():
    P = threo.pointarray([1, 2, 3], [4, 5, 6])
    assert len(P) == 3 and P[1] == (2, 5)
    Q = threo.pointarray([(1, 4), (2, 5)])
    assert Q.tolist() == [(1, 4), (2, 5)]
    R = threo.pointarray([1, 2, 3], 0)  # scalars broadcast
    assert list(R.y) == [0, 0, 0]


def test_point_views_are_live():
    P = threo.pointarray([0, 1], [0, 1])
    v0 = P._version
    p = P[1]
    p.x = 10
    assert P.x[1] == 10
    assert P._version > v0
    P[0] = (3, 4)
    assert P[0] == (3, 4)


def test_coordinate_arrays_are_read_only():
    P = threo.pointarray([0, 1], [0, 1])
    with pytest.raises(ValueError):
        P.x[0] = 5
    P.x = [7, 8]
    assert list(P.x) == [7, 8]


def test_pointarray_mutation_methods():
    P = threo.pointarray()
    P.append((1, 2))
    P.extend([(3, 4), Point(5, 6)])
    P.insert(0, (0, 0))
    assert len(P) == 4
    last = P.pop()
    assert last == (5, 6) and len(P) == 3
    del P[0]
    assert P.tolist() == [(1, 2), (3, 4)]


def test_point_arithmetic_and_unpacking():
    a = threo.point(1, 2)
    b = a + (1, 1)
    assert b == (2, 3)
    x, y = 2 * a
    assert (x, y) == (2, 4)
    assert abs(threo.point(3, 4)) == 5


def test_distance_is_vectorised():
    P = threo.pointarray([0, 3, 0], [0, 4, 1])
    d = threo.distance(P[0], P)
    assert list(d) == [0, 5, 1]
    assert threo.distance((0, 0), (3, 4)) == 5
    # the nearest-neighbour expression from the Desmos screenshot
    D = threo.mean([threo.sort(threo.distance(P[i], P))[1] for i in range(len(P))])
    assert D == pytest.approx((1 + math.sqrt(18) + 1) / 3)


def test_shapes():
    sq = threo.polygon([(0, 0), (2, 0), (2, 2), (0, 2)])
    assert sq.area == 4 and sq.perimeter == 8
    assert threo.segment((0, 0), (3, 4)).length == 5
    assert threo.circle((0, 0), 2).area == pytest.approx(4 * math.pi)
    assert threo.angle((1, 0), (0, 0), (0, 1)) == pytest.approx(math.pi / 2)


def test_transformations():
    p = threo.rotate(threo.point(1, 0), math.pi / 2)
    assert p.x == pytest.approx(0, abs=1e-12) and p.y == pytest.approx(1)
    P = threo.translate(threo.pointarray([0, 1], [0, 0]), (1, 2))
    assert P.tolist() == [(1, 2), (2, 2)]
    c = threo.dilate(threo.circle((1, 1), 1), 3)
    assert (c.center.x, c.center.y, c.r) == (3, 3, 3)
    r = threo.reflect(threo.point(1, 2), threo.line((0, 0), (1, 0)))
    assert r.x == pytest.approx(1) and r.y == pytest.approx(-2)
    mid = threo.midpoint((0, 0), (2, 4))
    assert mid == (1, 2)


def test_numpy_interop():
    P = threo.pointarray([1, 2], [3, 4])
    arr = np.asarray(P)
    assert arr.shape == (2, 2)
    assert isinstance(P + (1, 1), PointArray)
