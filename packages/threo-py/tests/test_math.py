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


@pytest.mark.parametrize("b", [0.5, 1, 2, 3, 4, 5, 7, 12])
def test_sine_regression_finds_the_frequency(b):
    # a sine has many local minima; the fit must find the right one, written as Desmos would
    X = threo.seq(0, 10, 0.05)
    Y = 2 * np.sin(b * X + 0.3) + 1
    fit = threo.regress(lambda x, a, b, c, d: a * threo.sin(b * x + c) + d, X, Y)
    assert fit.r2 > 0.9999
    assert fit.params == pytest.approx({"a": 2, "b": b, "c": 0.3, "d": 1}, abs=1e-6)


def test_regression_on_noisy_data_and_after_a_small_change():
    rng = np.random.default_rng(3)
    X = threo.seq(0, 10, 0.05)
    Y = 2 * np.sin(4 * X + 0.3) + 1 + rng.normal(0, 0.5, len(X))
    model = lambda x, a, b, c, d: a * threo.sin(b * x + c) + d  # noqa: E731
    fit = threo.regress(model, X, Y)
    assert fit.b == pytest.approx(4, abs=0.02) and fit.r2 > 0.85
    Y[10] += 1  # as if a point were dragged: the fit follows
    again = threo.regress(model, X, Y)
    assert again.b == pytest.approx(4, abs=0.02) and again.r2 > 0.85
    # other nonlinear models still fit
    damped = 4 * np.exp(-0.3 * X) * np.sin(6 * X)
    decay = threo.regress(lambda x, a, k, b: a * np.exp(-k * x) * np.sin(b * x), X, damped)
    assert decay.params == pytest.approx({"a": 4, "k": 0.3, "b": 6}, abs=1e-6)


@pytest.mark.parametrize("f, a, b", [
    (lambda x: 1 / x, 0, 1), (lambda x: 1 / x, -1, 1), (lambda x: 1 / x, 1, math.inf),
    (np.tan, 0, math.pi), (lambda x: 1 / (x - 2) ** 2, 0, 3), (lambda x: 1 / np.sqrt(x), 0, math.inf),
    (lambda x: x**-1.1, 0, 1), (lambda x: 1 / (x - 0.3), 0, 1), (lambda x: 1 / x, 0.0, 2.0),
])
def test_an_integral_that_diverges_is_undefined(f, a, b):
    with pytest.warns(RuntimeWarning, match="doesn't converge"):
        assert math.isnan(threo.integral(f, a, b))


@pytest.mark.parametrize("f, a, b, value", [
    (lambda x: 1 / np.sqrt(x), 0, 1, 2), (lambda x: 1 / np.sqrt(np.abs(x - 1)), 0, 2, 4),
    (lambda x: np.log(np.abs(x - 1)), 0, 2, -2), (lambda x: x ** -0.8, 0, 1, 5),
    (lambda x: np.exp(-x * x), -math.inf, math.inf, math.sqrt(math.pi)), (lambda x: 1 / x**2, 1, math.inf, 1),
    (lambda x: np.sqrt(1 - x * x), -1, 1, math.pi / 2),
    # spikes that integrate however slowly they do it, at the ends or anywhere inside
    (lambda x: x**-0.9, 0, 1, 10), (lambda x: x**-0.99, 0, 1, 100),
    (lambda x: np.abs(x - 1) ** -0.9, 0, 2, 20),
    (lambda x: np.abs(x - 0.3) ** -0.9, 0, 1, 10 * (0.3**0.1 + 0.7**0.1)),
    (lambda x: 1 / np.sqrt(np.sin(x)), 0, 1, 2.0348053192075),
    # plain Python that raises at the spike instead of giving inf
    (lambda x: 1 / math.sqrt(abs(x - 1)), 0, 2, 4),
    (lambda x: math.log(abs(x - 1)), 0, 2, -2),
])
def test_integrals_with_spikes_or_infinite_limits(f, a, b, value):
    assert threo.integral(f, a, b) == pytest.approx(value, rel=1e-6)


@pytest.mark.parametrize("f, value, rel", [
    # an exponent within a hair of 1 still converges: to as many digits as floats allow
    (lambda x: x**-0.9999995, 1 / 5e-7, 1e-9), (lambda x: x**-0.999999999, 1e9, 1e-6),
    # like 1/x until 1e-16, then it stops growing: never infinite, so not a pole
    (lambda x: 1 / (x + 1e-16), math.log1p(1e16), 1e-12),
    # its exponent only settles on 0.99 very close to 0, and the answer waits for it
    (lambda x: x**-0.99 * (1 + x**0.1), 100 + 1 / 0.11, 1e-9),
])
def test_integrals_that_only_just_converge(f, value, rel):
    assert threo.integral(f, 0, 1) == pytest.approx(value, rel=rel)


@pytest.mark.parametrize("f, a, b, value", [
    # x outside the inner integral too: its 15 sample points used to be paired off with u's
    (lambda x: x * threo.integral(lambda u: np.exp(x * u), 0, 1), 0, 1, math.e - 2),
    (lambda x: x + threo.integral(lambda u: x * u**2, 0, 1), 0, 1, 2 / 3),
    (lambda x: threo.integral(lambda u: x * u**2, 0, 3), 0, 1, 4.5),
    (lambda x: x * threo.integral(lambda u: u, 0, x), 0, 1, 1 / 8),  # a limit that depends on x
    (lambda x: x * threo.integral(lambda u: np.exp(-u * u - x * x), -math.inf, math.inf), 0, math.inf,
     math.sqrt(math.pi) / 2),
    (lambda x: x * threo.integral(lambda y: y * threo.integral(lambda z: np.exp(x * y * z), 0, 1), 0, 1), 0, 1,
     sum(1 / (math.factorial(n) * (n + 1) * (n + 2) ** 2) for n in range(20))),
])
def test_integrals_inside_integrals(f, a, b, value):
    assert threo.integral(f, a, b) == pytest.approx(value, rel=1e-9)


@pytest.mark.parametrize("n", [2, 14, 15, 16])  # 15 is how many points are sampled at once
def test_integrating_one_of_two_variables(n):
    def G(x):
        return threo.integral(lambda u: np.exp(x * u), 0, 1)

    x = np.linspace(0.1, 2, n)
    assert G(2.0) == pytest.approx((math.e**2 - 1) / 2) and isinstance(G(2.0), float)
    assert G(x) == pytest.approx((np.exp(x) - 1) / x)
    grid = np.array([x, x + 1])
    assert G(grid) == pytest.approx((np.exp(grid) - 1) / grid)
    # a spike that is somewhere else for every x, limits the wrong way round, and plain Python
    spike = threo.integral(lambda u: 1 / np.sqrt(np.abs(u - x / 3)), 1, 0)
    assert spike == pytest.approx(-2 * (np.sqrt(x / 3) + np.sqrt(1 - x / 3)), rel=1e-6)
    assert threo.integral(lambda u: x * math.exp(u), 0, 1) == pytest.approx(x * (math.e - 1))


def test_integrating_a_function_that_gives_arrays_of_one():
    # like scipy's gaussian_kde: still a number
    v = threo.integral(lambda u: np.atleast_1d(u) ** 2, 0, 3)
    assert isinstance(v, float) and v == pytest.approx(9)


def test_a_hard_integral_shows_the_digits_it_is_sure_of():
    # sin(1/x) wiggles infinitely often near 0: within its budget it gets three digits right
    v = threo.integral(lambda x: np.sin(1 / x), 0, 1)
    assert v == pytest.approx(0.5040670619, abs=1e-3) and len(repr(v)) < 8


def test_a_derivative_of_a_derivative_is_a_higher_derivative():
    def f(x):
        return x**3

    d1 = threo.derivative(f)
    d2 = threo.derivative(d1)
    d3 = threo.derivative(d2)
    assert d2(2.0) == 12 and d3(2.0) == 6  # exactly: digits that are rounding noise are dropped
    assert d3.__name__ == "f'''" and threo.derivative(d1, 2.0) == 12


@pytest.mark.parametrize("f,x,n,exact", [
    (lambda x: x**2, 3.0, 1, 6.0),
    (lambda x: x**4, 1.5, 4, 24.0),
    (lambda x: x**3, -7.3, 2, -43.8),
    (np.sin, 1.0, 2, -np.sin(1.0)),
    (np.exp, 2.0, 3, np.exp(2.0)),
    (np.log, 3.0, 1, 1 / 3),
    (lambda x: np.sin(100 * x), 0.3, 1, 100 * np.cos(30.0)),
])
def test_derivatives_are_accurate_to_the_digits_they_show(f, x, n, exact):
    d = threo.derivative(f, x, n)
    assert d == pytest.approx(exact, rel=1e-7)
    digits = len(repr(d).split(".")[1])  # every digit shown is right
    assert abs(d - exact) <= 0.5 * 10.0**-digits + 1e-12 * abs(exact)


def test_colours_are_checked():
    from threo.style import resolve

    assert resolve("blue", 0) == "#2f6fbf" and resolve("Light Blue", 0) == "lightblue"
    for ok in ("#abc", "#a1b2c3", "#a1b2c3d4", "rgb(1, 2, 3)", "hsla(120, 50%, 40%, 0.5)", "rebeccapurple"):
        assert resolve(ok, 0) == ok
    with pytest.raises(ValueError, match="Did you mean 'purple'"):
        threo.plot(lambda x: x, color="blurple")
    h = threo.plot(lambda x: x)
    with pytest.raises(ValueError, match="isn't a colour"):
        h.color = "nonsense"


def test_a_model_that_overflows_for_some_parameters_still_fits():
    # plain math.exp overflows while the scan tries large rates: those just fit badly
    X = np.linspace(0, 10, 40)
    Y = 2 * np.exp(0.3 * X) + np.random.default_rng(0).normal(0, 1, len(X))
    fit = threo.regress(lambda x, a, b: a * math.exp(b * x), X, Y)
    assert fit.b == pytest.approx(0.3, abs=0.02) and fit.r2 > 0.99


def test_a_wrapped_model_starts_from_its_last_fit(monkeypatch):
    import sys

    R = sys.modules["threo.regress"]

    @threo.fn  # as a def in a cell is
    def wave(x, a, b, c, d):
        return a * np.sin(b * x + c) + d

    X = np.linspace(0, 10, 60)
    Y = 2 * np.sin(3 * X + 0.3) + 1 + np.random.default_rng(1).normal(0, 0.1, len(X))
    first = threo.regress(wave, X, Y)
    monkeypatch.setattr(R, "_scan_starts", lambda *a, **k: pytest.fail("searched again"))
    Y[5] += 0.2  # a point dragged a little
    again = threo.regress(wave, X, Y)
    assert again.b == pytest.approx(first.b, abs=0.01)
