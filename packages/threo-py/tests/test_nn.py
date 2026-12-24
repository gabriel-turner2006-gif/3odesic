import asyncio

import numpy as np
import pytest

import threo
from threo import nn
from threo.plotting import _model_field

from test_kernel import Harness, run


def numeric_grad(f, x, eps=1e-6):
    g = np.zeros_like(x)
    for i in np.ndindex(x.shape):
        old = x[i]
        x[i] = old + eps
        hi = f()
        x[i] = old - eps
        lo = f()
        x[i] = old
        g[i] = (hi - lo) / (2 * eps)
    return g


@pytest.mark.parametrize("expr", [
    lambda a, b: (a * b + a / (b * b + 1)).sum(),
    lambda a, b: ((a @ b.T) ** 2).mean(),
    lambda a, b: (a - b.mean(axis=0, keepdims=True)).tanh().sum(),
    lambda a, b: (a[1:, :] * 3 - 1).sigmoid().sum() + b.sum(axis=1).relu().sum(),
    lambda a, b: (np.sin(a) * np.exp(b / 4) + np.cos(b) ** 2 + (a * a + 1).log() + (b * b + 1).sqrt()).sum(),
    lambda a, b: (a.reshape(-1) * b.T.reshape(-1)).sum() + (2.0 ** a).sum() + (-a).abs().sum(),
])
def test_gradients_match_numeric_estimates(expr):
    rng = np.random.default_rng(3)
    a = nn.Tensor(rng.normal(size=(3, 2)), requires_grad=True)
    b = nn.Tensor(rng.normal(size=(3, 2)), requires_grad=True)
    expr(a, b).backward()
    for t in (a, b):
        want = numeric_grad(lambda: float(expr(a, b).data), t.data)
        assert np.allclose(t.grad, want, atol=1e-5), (t.grad, want)


def test_losses_have_exact_gradients_and_stay_finite():
    rng = np.random.default_rng(0)
    z = nn.Tensor(rng.normal(size=(6, 1)) * 3, requires_grad=True)
    y = np.array([0, 1, 1, 0, 1, 0])
    nn.bce(z, y).backward()
    assert np.allclose(z.grad, numeric_grad(lambda: float(nn.bce(z, y).data), z.data), atol=1e-6)
    assert np.isfinite(float(nn.bce(nn.tensor([[800.0], [-800.0]]), [0, 1]).data))
    s = nn.Tensor(rng.normal(size=(5, 3)), requires_grad=True)
    k = np.array([0, 2, 1, 1, 0])
    nn.cross_entropy(s, k).backward()
    assert np.allclose(s.grad, numeric_grad(lambda: float(nn.cross_entropy(s, k).data), s.data), atol=1e-6)
    m = nn.Tensor(rng.normal(size=(4, 1)), requires_grad=True)
    nn.mse(m, [1, 2, 3, 4]).backward()
    assert np.allclose(m.grad[:, 0], (m.data[:, 0] - [1, 2, 3, 4]) / 2)


def test_an_mlp_learns_a_curved_boundary():
    rng = np.random.default_rng(1)
    X = rng.uniform(-2, 2, size=(80, 2))
    y = (X[:, 0] ** 2 + X[:, 1] ** 2 < 1.5).astype(float)
    net = nn.MLP([2, 12, 12, 1])
    opt = nn.Adam(net, lr=0.03)
    first = opt.step(nn.bce(net(X), y))
    for _ in range(400):
        last = opt.step(nn.bce(net(X), y))
    assert last < first / 10
    assert nn.accuracy(net, X, y) > 0.97
    # one input: a list of numbers is a column of samples
    f = nn.MLP([1, 16, 1])
    xs = np.linspace(-2, 2, 40)
    o = nn.SGD(f, lr=0.1, momentum=0.9)
    for _ in range(300):
        o.step(nn.mse(f(xs), np.sin(xs)))
    assert float(nn.mse(f(xs), np.sin(xs)).data) < 0.01


def test_optimizer_state_lives_on_the_parameters():
    net = nn.MLP([2, 4, 1])
    X, y = np.array([[0.0, 1.0], [1.0, 0.0]]), np.array([0, 1])
    nn.Adam(net, lr=0.01).step(nn.bce(net(X), y))
    nn.Adam(net, lr=0.05).step(nn.bce(net(X), y))  # re-created, as when a slider moves
    assert net.parameters()[0].state["adam"][2] == 2
    v = net._version
    nn.Adam(net).step(nn.bce(net(X), y))
    assert net._version == v + 1  # each step tells the graph to redraw
    w = net.parameters()[0].data.copy()
    net.reset()
    assert net.parameters()[0].state == {} and not np.array_equal(net.parameters()[0].data, w)


def test_grad_differentiates_functions_exactly():
    df = nn.grad(lambda x: x**3 - 2 * x)
    assert df(2.0) == pytest.approx(10.0)
    assert np.allclose(df(np.array([0.0, 1.0])), [-2.0, 1.0])
    assert repr(df) == "grad(<lambda>)"
    g = nn.grad(lambda v: (v**2).sum())
    assert np.allclose(g(np.array([1.0, -3.0])), [2.0, -6.0])
    assert np.allclose(nn.grad(lambda x: threo.sin(x))(np.array([0.0, np.pi])), [1.0, -1.0])
    with pytest.raises(TypeError, match="maximum"):
        nn.grad(lambda x: np.maximum(x, 0))(1.0)


def test_labeled_and_accuracy():
    A = threo.pointarray([(0, 0), (1, 1)])
    X, y = nn.labeled(A, [(5, 5)], np.array([[7.0, 7.0], [8.0, 8.0]]))
    assert X.shape == (5, 2) and list(y) == [0, 0, 1, 2, 2]
    net = nn.MLP([2, 3])
    assert 0 <= nn.accuracy(net, X, y) <= 1


def test_plotting_a_network_draws_its_curve_or_regions():
    threo.clear()
    assert threo.plot(nn.MLP([1, 4, 1])).kind == "fn"
    h = threo.plot(nn.MLP([2, 4, 1]))
    assert h.kind == "region"
    hs = threo.plot(nn.MLP([2, 4, 3]))
    assert [p.kind for p in hs] == ["region"] * 3
    with pytest.raises(TypeError, match="3"):
        threo.plot(nn.MLP([3, 1]))
    # the region field is the network's score: positive exactly where it says class 1
    net = h.source
    x, y = np.meshgrid(np.linspace(-2, 2, 7), np.linspace(-2, 2, 5))
    field = _model_field(net)(x, y)
    want = net.predict(np.column_stack([x.ravel(), y.ravel()]))[:, 0].reshape(x.shape)
    assert np.allclose(field, want)
    data = h.to_protocol()["data"]
    assert data["values"].size == data["nx"] * data["ny"]
    # several classes: one region each, and every point belongs to exactly one
    fields = [_model_field(p.source)(x, y) for p in hs]
    assert np.all(sum(f > 0 for f in fields) == 1)
    threo.clear()


def test_tensors_show_as_values():
    from threo._display import format_value

    assert format_value(nn.tensor(0.25)) == {"type": "scalar", "text": "0.25"}
    assert format_value(nn.tensor([1.0, 2.0]))["type"] == "list"
    assert "parameters" in format_value(nn.MLP([2, 3, 1]))["text"]


CLASSIFIER = (
    "A = threo.pointarray([(-0.5, 0.2), (0.3, 0.6), (0.1, -0.4)])\nthreo.plot(A)",
    "B = threo.pointarray([(-2, -1.5), (2, -1.2), (0.2, 2.2), (-2.1, 1.4), (2, 1.6)])\nthreo.plot(B)",
    "X, y = threo.nn.labeled(A, B)",
    "net = threo.nn.MLP([2, 8, 8, 1])",
    "opt = threo.nn.Adam(net, lr=0.05)",
    "@threo.loop(fps=200)\ndef train():\n    for _ in range(3):\n        opt.step(threo.nn.bce(net(X), y))",
    "loss = threo.nn.bce(net(X), y)",
    "threo.plot(net)",
)


def test_a_classifier_keeps_training_while_its_data_is_dragged():
    async def go():
        h = Harness()
        await h.sync(*CLASSIFIER)
        loss0 = float(h.value("loss").data)
        net = h.value("net")
        await asyncio.sleep(0.25)
        loss1 = float(h.value("loss").data)
        assert loss1 < loss0  # the loss cell follows the training loop
        assert h.r("c7")["error"] is None
        steps = net.parameters()[0].state["adam"][2]
        assert steps > 10
        # drag a point: the data changes, the network carries on from its current weights
        await h.k.handle({"type": "drag", "id": "c0:1", "index": 0, "x": 1.8, "y": -1.0})
        assert h.value("X")[0].tolist() == [1.8, -1.0]
        assert h.value("net") is net and h.runs("c3") == 1
        await asyncio.sleep(0.1)
        assert net.parameters()[0].state["adam"][2] > steps
        # a new learning rate keeps the momentum it had built up
        await h.edit("c4", "opt = threo.nn.Adam(net, lr=0.01)")
        assert h.value("net") is net and h.value("opt").lr == 0.01
        assert net.parameters()[0].state["adam"][2] > steps
        h.k.close()

    run(go())


def test_a_network_starts_from_the_same_weights_until_reroll():
    async def go():
        h = Harness()
        await h.sync("net = threo.nn.MLP([2, 4, 1])")
        w = h.value("net").parameters()[0].data.copy()
        await h.edit("c0", "net = threo.nn.MLP([2, 4, 1])  # again")
        assert np.array_equal(h.value("net").parameters()[0].data, w)
        h.k.close()

    run(go())


def test_replotting_an_unchanged_network_sends_nothing_new():
    async def go():
        h = Harness()
        await h.sync("net = threo.nn.MLP([2, 4, 1])", "threo.plot(net)\nk = 1")
        regions = lambda: [o for o in h.ops if o["op"] == "upsert" and o["obj"]["kind"] == "region"]  # noqa: E731
        assert len(regions()) == 1
        await h.edit("c1", "threo.plot(net)\nk = 2")  # the cell re-runs; the network is the same
        assert len(regions()) == 1
        await h.edit("c1", "threo.plot(net, color='red')\nk = 2")
        assert len(regions()) == 2
        h.k.close()

    run(go())
