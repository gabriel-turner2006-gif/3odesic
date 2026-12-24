import inspect
import math

import numpy as np
import pytest

import threo


def test_stats_reference_values():
    data = [2, 4, 4, 4, 5, 5, 7, 9]
    assert threo.mean(data) == 5
    assert threo.median(data) == 4.5
    assert threo.stdevp(data) == pytest.approx(2.0)
    assert threo.stdev(data) == pytest.approx(2.138089935299395)
    assert threo.var(data) == pytest.approx(4.571428571428571)
    assert threo.varp(data) == pytest.approx(4.0)
    assert threo.mad(data) == pytest.approx(1.5)
    assert threo.quartile(data, 2) == 4.5
    assert threo.stats(data)["max"] == 9


def test_correlation():
    x = [1, 2, 3, 4, 5]
    y = [2, 4, 5, 4, 5]
    assert threo.corr(x, y) == pytest.approx(0.7745966692414834)
    assert threo.cov(x, y) == pytest.approx(1.5)
    assert threo.covp(x, y) == pytest.approx(1.2)
    assert threo.spearman([1, 2, 3, 4], [10, 20, 20, 40]) == pytest.approx(0.9486832980505138)


def test_mean_of_points_is_centroid():
    P = threo.pointarray([0, 2, 4], [0, 0, 3])
    c = threo.mean(P)
    assert (c.x, c.y) == (2, 1)


def test_distributions():
    n = threo.normaldist(0, 1)
    assert n.cdf(1.959963984540054) == pytest.approx(0.975)
    assert n.pdf(0) == pytest.approx(1 / math.sqrt(2 * math.pi))
    assert n.cdf(-1, 1) == pytest.approx(0.6826894921370859)
    assert n.quantile(0.975) == pytest.approx(1.959963984540054, abs=1e-8)
    t = threo.tdist(5)
    assert t.cdf(2.015048373333023) == pytest.approx(0.95, abs=1e-9)
    assert t.cdf(0) == pytest.approx(0.5)
    b = threo.binomialdist(10, 0.5)
    assert b.pdf(5) == pytest.approx(0.24609375)
    assert b.cdf(5) == pytest.approx(0.623046875)
    assert b.cdf(3, 5) == pytest.approx(0.623046875 - 0.0546875)
    p = threo.poissondist(3)
    assert p.pdf(2) == pytest.approx(0.22404180765538775)
    assert p.cdf(2) == pytest.approx(0.42319008112684353)
    u = threo.uniformdist(0, 4)
    assert u.cdf(1) == 0.25 and u.mean == 2 and u.var == pytest.approx(4 / 3)


def test_linear_regression_is_exact():
    x = np.linspace(0, 10, 20)
    y = 3 * x - 2
    fit = threo.regress(lambda x, m, b: m * x + b, x, y)
    assert fit.m == pytest.approx(3) and fit.b == pytest.approx(-2)
    assert fit.r2 == pytest.approx(1)
    assert fit(1) == pytest.approx(1)


def test_nonlinear_regression_recovers_parameters():
    x = np.linspace(0, 4, 40)
    y = 1.5 * np.exp(0.7 * x)
    fit = threo.regress(lambda x, a, k: a * np.exp(k * x), x, y)
    assert fit.a == pytest.approx(1.5, rel=1e-5) and fit.k == pytest.approx(0.7, rel=1e-5)
    s = threo.regress(lambda x, A, w: A * np.sin(w * x), x, 2 * np.sin(1.3 * x), guess={"A": 1, "w": 1.2})
    assert s.A == pytest.approx(2, rel=1e-4) and s.w == pytest.approx(1.3, rel=1e-4)


def test_regression_helpers():
    x = [1, 2, 3, 4, 5]
    assert threo.linreg(x, [2, 4, 6, 8, 10]).m == pytest.approx(2)
    assert threo.polyreg(x, [1, 4, 9, 16, 25], 2).a2 == pytest.approx(1)
    assert threo.powreg(x, [3 * v**1.5 for v in x]).b == pytest.approx(1.5, rel=1e-6)
    assert threo.logreg(x, [1 + 2 * math.log(v) for v in x]).b == pytest.approx(2)


def test_calculus():
    assert threo.derivative(lambda x: x**3, 2) == pytest.approx(12, rel=1e-6)
    assert threo.derivative(np.sin, 0, 2) == pytest.approx(0, abs=1e-4)
    d = threo.derivative(np.exp)
    assert d(1) == pytest.approx(math.e, rel=1e-6)
    assert threo.integral(lambda x: x**2, 0, 3) == pytest.approx(9)
    assert threo.integral(np.sin, 0, math.pi) == pytest.approx(2)
    assert threo.integral(lambda x: np.exp(-x * x), -math.inf, math.inf) == pytest.approx(math.sqrt(math.pi), rel=1e-7)
    assert threo.summation(lambda k: k, 1, 100) == 5050
    assert threo.product(lambda k: k, 1, 5) == 120


def test_number_functions():
    assert threo.mod(-1, 3) == 2
    assert threo.gcd(12, 18, 30) == 6
    assert threo.lcm(4, 6) == 12
    assert threo.nCr(5, 2) == 10 and threo.nPr(5, 2) == 20
    assert threo.factorial(5) == 120
    assert threo.round(2.5) == 3 and threo.round(-2.5) == -3
    assert threo.round(3.14159, 2) == pytest.approx(3.14)
    assert threo.log(100) == pytest.approx(2)
    assert threo.ln(math.e) == pytest.approx(1)
    assert threo.min([3, 1, 2]) == 1 and threo.max(3, 7) == 7


def test_lists():
    assert list(threo.seq(5)) == [1, 2, 3, 4, 5]
    assert list(threo.seq(0, 1, 0.25)) == [0, 0.25, 0.5, 0.75, 1]
    assert list(threo.sort([3, 1, 2])) == [1, 2, 3]
    assert threo.sort(["a", "b", "c"], [3, 1, 2]) == ["b", "c", "a"]
    assert threo.unique([1, 2, 1, 3, 2]) == [1, 2, 3]
    assert list(threo.join([1, 2], 3, [4])) == [1, 2, 3, 4]
    assert threo.total([1, 2, 3]) == 6
    assert threo.count([1, 5, 7], lambda v: v > 2) == 2
    nested = [[1, 2], {"a": {3}}]  # nested structures are plain Python
    assert threo.length(nested) == 2


def test_random_ranges_and_seed():
    threo.seed(42)
    a = threo.unirandom(1000, 2, 3)
    assert a.min() >= 2 and a.max() < 3 and len(a) == 1000
    threo.seed(42)
    assert np.array_equal(threo.unirandom(1000, 2, 3), a)
    r = threo.randint(500, 1, 6)
    assert r.min() >= 1 and r.max() <= 6
    assert sorted(threo.shuffle([1, 2, 3, 4])) == [1, 2, 3, 4]
    assert threo.choice([7]) == 7
    assert abs(threo.normrandom(5000, 10, 2).mean() - 10) < 0.2


def test_colors():
    assert threo.rgb(255, 0, 0) == "#ff0000"
    assert threo.hsv(120, 1, 1) == "#00ff00"


def test_functions_combine_like_math():
    @threo.fn
    def f(x):
        return x**2 - 1

    @threo.fn
    def g(x):
        return 2 * x

    xs = np.array([0.0, 1.0, 2.0])
    assert f(3) == 8  # still calls the same
    assert list((f**2)(xs)) == [1, 0, 9]
    assert list((3 * f + 1)(xs)) == [-2, 1, 10]
    assert list((f + g)(xs)) == [-1, 2, 7]
    assert list((f / g)(np.array([1.0, 2.0]))) == [0, 0.75]
    assert list((f @ g)(xs)) == [-1, 3, 15]  # f(g(x))
    assert list((-f)(xs)) == [1, 0, -3]
    assert np.allclose(threo.sin(f)(xs), np.sin(f(xs)))
    assert np.allclose(np.exp(-(f**2))(xs), np.exp(-(f(xs) ** 2)))
    assert repr(f**2) == "f**2" and repr(2 * f + g) == "(2*f) + g"
    assert repr(threo.sin(f) + 1) == "sin(f) + 1" and repr(f @ g) == "f(g)" and repr(abs(f - g)) == "abs(f - g)"
    assert repr(threo.sin(f) ** 2) == "sin(f)**2" and repr(-(f + g)) == "-(f + g)"
    assert list(inspect.signature(f**2).parameters) == ["x"]  # parameter names survive
    # a combined model still fits: regress reads the parameter names from it
    model = threo.fn(lambda x, a, b: a * x + b)
    X = np.linspace(0, 1, 20)
    fit = threo.regress(model * 2, X, 4 * X + 2)
    assert np.isclose(fit.params["a"], 2) and np.isclose(fit.params["b"], 1)


def test_derivative_of_a_function_is_a_function():
    def f(x):
        return x**3

    d = threo.derivative(f)
    assert np.isclose((d * 2)(1.0), 6)
    assert d.__name__ == "f'" and threo.derivative(f, n=2).__name__ == "f''"


def test_big_integers_display_in_scientific_notation():
    from threo._display import format_value

    assert format_value(10**1000) == {"type": "scalar", "text": "1×10^1000", "exact": "1" + "0" * 1000}
    assert format_value(123456789012)["text"] == "123456789012"
    assert format_value(-(2**64))["text"] == "-1.84467440737×10^19"
    assert "exact" not in format_value(10**5000)  # past Python's digit limit: no exact form
    assert format_value(10**100000 + 7)["text"] == "1×10^100000"
