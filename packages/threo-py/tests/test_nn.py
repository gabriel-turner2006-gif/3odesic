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


@pytest.mark.parametrize("stride,padding", [(1, 0), (1, 1), (2, 1)])
def test_convolution_gradients_match_numeric_estimates(stride, padding):
    rng = np.random.default_rng(4)
    conv = nn.Conv2d(2, 3, kernel=3, stride=stride, padding=padding)
    x = nn.Tensor(rng.normal(size=(2, 2, 6, 5)), requires_grad=True)
    r = rng.normal(size=conv(x).shape)  # a random weighting, so every output position matters

    def loss():
        return (conv(x) * r).sum()

    loss().backward()
    for t in (x, conv.W, conv.b):
        want = numeric_grad(lambda: float(loss().data), t.data)
        assert np.allclose(t.grad, want, atol=1e-5)


def test_convolution_matches_a_direct_sum():
    rng = np.random.default_rng(5)
    conv = nn.Conv2d(2, 4, kernel=3, padding=1)
    x = rng.normal(size=(1, 2, 5, 5))
    out = conv.predict(x)
    xp = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
    want = np.zeros((1, 4, 5, 5))
    for f in range(4):
        for i in range(5):
            for j in range(5):
                want[0, f, i, j] = (xp[0, :, i:i + 3, j:j + 3] * conv.W.data[f]).sum() + conv.b.data[f]
    assert np.allclose(out, want)
    # one image (H, W), or a stack (N, H, W), works when there is one channel
    one = nn.Conv2d(1, 2, kernel=3)
    assert one.predict(np.ones((6, 6))).shape == (1, 2, 4, 4)
    assert one.predict(np.ones((3, 6, 6))).shape == (3, 2, 4, 4)
    with pytest.raises(ValueError, match="expects 1 channels"):
        one(np.ones((1, 2, 6, 6)))


def test_max_pooling_keeps_the_largest_value_and_routes_its_gradient():
    x = nn.Tensor(np.arange(32, dtype=float).reshape(1, 2, 4, 4), requires_grad=True)
    out = nn.MaxPool2d(2)(x)
    assert out.shape == (1, 2, 2, 2)
    assert np.array_equal(out.data[0, 0], [[5, 7], [13, 15]])
    out.sum().backward()
    assert x.grad.sum() == 8 and x.grad[0, 0, 1, 1] == 1 and x.grad[0, 0, 0, 0] == 0
    tie = nn.Tensor(np.ones((1, 1, 2, 2)), requires_grad=True)
    nn.MaxPool2d(2)(tie).sum().backward()
    assert tie.grad.sum() == 1  # a tie sends the gradient to one value, not all of them
    odd = nn.MaxPool2d(2)(nn.tensor(np.ones((1, 1, 5, 5))))
    assert odd.shape == (1, 1, 2, 2)  # the last row and column don't fill a block


def test_a_small_cnn_learns_to_tell_stripes_apart():
    rng = np.random.default_rng(6)
    X = rng.normal(0, 0.3, size=(64, 1, 8, 8))
    y = np.arange(64) % 2
    X[y == 0, 0, :, 3] += 2  # vertical stripe
    X[y == 1, 0, 3, :] += 2  # horizontal stripe
    net = nn.Sequential(nn.Conv2d(1, 4, kernel=3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
                        nn.Flatten(), nn.Linear(64, 2))
    opt = nn.Adam(net, lr=0.02)
    for _ in range(60):
        opt.step(nn.cross_entropy(net(X), y))
    assert nn.accuracy(net, X, y) == 1.0
    assert "Conv2d(1 → 4, 3×3, padding 1)" in repr(net.layers[0]) and "MaxPool2d(2)" in repr(net)


def test_weights_save_and_load(tmp_path):
    net = nn.Sequential(nn.Conv2d(1, 2, kernel=3), nn.ReLU(), nn.Flatten(), nn.Linear(8, 3))
    names = [n for n, _ in net.named_parameters()]
    assert names == ["layers.0.W", "layers.0.b", "layers.3.W", "layers.3.b"]
    x = np.random.default_rng(7).normal(size=(2, 1, 4, 4))
    before = net.predict(x)
    net.save(str(tmp_path / "w.npz"))
    other = nn.Sequential(nn.Conv2d(1, 2, kernel=3), nn.ReLU(), nn.Flatten(), nn.Linear(8, 3))
    for _, prm in other.named_parameters():
        prm.data[:] = 0
    assert not np.allclose(other.predict(x), before)
    other.load(str(tmp_path / "w.npz"))
    assert np.allclose(other.predict(x), before)
    with pytest.raises(ValueError, match="missing"):
        nn.MLP([2, 3]).load_state_dict(net.state_dict())
    bad = net.state_dict()
    bad["layers.3.W"] = np.zeros((3, 3))
    with pytest.raises(ValueError, match="needs"):
        other.load_state_dict(bad)


def test_reset_gives_conv_layers_fresh_weights():
    net = nn.Sequential(nn.Conv2d(1, 2, kernel=3), nn.Flatten(), nn.Linear(8, 1))
    net.layers[0].W.data[:] = 0
    net.reset()
    assert np.abs(net.layers[0].W.data).sum() > 0


def test_fit_trains_in_a_script_and_picks_the_loss():
    threo.seed(0)
    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, 2))
    y = (X[:, 0] * X[:, 1] > 0).astype(int)
    t = nn.fit(nn.MLP([2, 16, 16, 1]), X, y, lr=0.03, epochs=30)
    assert t.kind == "bce" and t.epoch == pytest.approx(30) and t.done
    assert t.accuracy > 0.95 and t.loss < 0.2
    assert t.predict([1, 1]) == 1 and t.predict([[1, -1], [-1, -1]]) == [0, 1]
    assert t.curve.shape == (len(t.losses), 2) and t.curve[-1, 0] == pytest.approx(30)
    assert "accuracy" in repr(t)
    # names as labels: one output per class, answers in the same names
    names = np.array(["a", "b", "c"])[(X[:, 0] > 0).astype(int) + (X[:, 1] > 0)]
    t3 = nn.fit(nn.MLP([2, 16, 3]), X, list(names), epochs=20)
    assert t3.kind == "cross_entropy" and t3.classes == ["a", "b", "c"]
    assert t3.predict([[2, 2], [-2, -2]]) == ["c", "a"]
    assert t3.probabilities([2, 2]).sum() == pytest.approx(1)
    # numbers: mean squared error, and a plain number back for one input
    xs = np.linspace(-3, 3, 100)
    t4 = nn.fit(nn.MLP([1, 32, 1]), xs, np.sin(xs), lr=0.02, epochs=150)
    assert t4.kind == "mse" and t4.accuracy is None
    assert t4.predict(1.0) == pytest.approx(np.sin(1.0), abs=0.1)


def test_fit_explains_data_that_does_not_fit_the_network():
    X = np.zeros((6, 2))
    with pytest.raises(ValueError, match="3 classes but the network has 1 output"):
        nn.fit(nn.MLP([2, 4, 1]), X, ["a", "b", "c", "a", "b", "c"])
    with pytest.raises(ValueError, match="6 samples but y has 5"):
        nn.fit(nn.MLP([2, 4, 2]), X, [0, 1, 0, 1, 0])
    with pytest.raises(ValueError, match="no data"):
        nn.fit(nn.MLP([2, 4, 2]), np.zeros((0, 2)), [])
    with pytest.raises(TypeError, match="threo.nn network"):
        nn.fit(lambda x: x, X, [0] * 6)


def test_fit_keeps_its_history_and_resets_with_the_network():
    X = np.random.default_rng(1).normal(size=(64, 2))
    y = (X[:, 0] > 0).astype(int)
    net = nn.MLP([2, 4, 1])
    first = len(nn.fit(net, X, y, epochs=2).losses)
    again = nn.fit(net, X, y, epochs=1)  # a re-run cell carries on
    assert again.epoch == pytest.approx(3) and len(again.losses) > first
    net.reset()
    assert nn.fit(net, X, y, epochs=1).epoch == pytest.approx(1)


def test_fit_trains_live_in_a_graph():
    async def go():
        h = Harness()
        await h.sync(
            "import numpy as np\nX = np.random.default_rng(0).normal(size=(200, 2))",
            "y = (X[:, 0] > X[:, 1]).astype(int)",
            "net = threo.nn.MLP([2, 8, 1])",
            "training = threo.nn.fit(net, X, y, lr=0.05, epochs=15)",
            "acc = training.accuracy",
        )
        t = h.value("training")
        assert t.loop is not None and h.r("c3")["error"] is None
        for _ in range(100):
            await asyncio.sleep(0.05)
            if t.done:
                break
        assert t.done and not t.loop.running and t.epoch == pytest.approx(15)
        assert h.value("acc") > 0.9  # the cell reading it followed along
        h.k.close()

    run(go())


def test_a_fit_cell_follows_its_data_but_not_its_own_training():
    async def go():
        h = Harness()
        await h.sync(*CLASSIFIER[:4], "training = threo.nn.fit(net, X, y, lr=0.05)", "threo.plot(net)")
        net, t = h.value("net"), h.value("training")
        runs = h.runs("c4")
        await asyncio.sleep(0.25)
        assert t.steps > 5 and h.runs("c4") == runs  # training doesn't re-run its own cell
        # a dragged point is new data: the cell re-runs and carries on from the current weights
        await h.k.handle({"type": "drag", "id": "c0:1", "index": 0, "x": 1.8, "y": -1.0})
        assert h.runs("c4") == runs + 1 and h.value("net") is net
        t2 = h.value("training")
        assert t2 is not t and t2.X[0].tolist() == [1.8, -1.0] and t2.steps >= t.steps
        h.k.close()

    run(go())


def test_weights_that_dont_fit_change_nothing():
    net = nn.MLP([2, 4, 1])
    before = [p.data.copy() for p in net.parameters()]
    state = net.state_dict()
    state[sorted(state)[-1]] = np.zeros((7, 7))  # the last one is the wrong shape
    for name in sorted(state)[:-1]:
        state[name] = state[name] + 1
    with pytest.raises(ValueError, match="shape"):
        net.load_state_dict(state)
    assert all(np.array_equal(p.data, b) for p, b in zip(net.parameters(), before))


def test_named_labels_need_one_output_each():
    X = np.zeros((4, 2))
    with pytest.raises(ValueError, match="2 labels .* 3 outputs"):
        nn.fit(nn.MLP([2, 4, 3]), X, ["cat", "dog", "cat", "dog"])


def test_resetting_the_network_starts_its_training_over():
    X = np.random.default_rng(2).normal(size=(40, 2))
    y = (X[:, 0] > 0).astype(int)
    net = nn.MLP([2, 4, 1])
    t = nn.fit(net, X, y, epochs=3)
    assert t.done and t.epoch == pytest.approx(3)
    net.reset()
    assert t.epoch == 0 and not t.done and t.losses == []
    t.run(3)
    assert t.done and t.epoch == pytest.approx(3)


def test_resetting_the_network_trains_a_finished_fit_again():
    async def go():
        h = Harness()
        await h.sync(
            "import numpy as np\nX = np.random.default_rng(0).normal(size=(60, 2))\ny = (X[:, 0] > 0).astype(int)",
            "net = threo.nn.MLP([2, 4, 1])",
            "training = threo.nn.fit(net, X, y, epochs=5)",
        )
        t = h.value("training")
        for _ in range(100):
            await asyncio.sleep(0.02)
            if t.done:
                break
        assert t.done and not t.loop.running
        h.value("net").reset()  # as a button would
        assert t.loop.running and not t.done
        for _ in range(100):
            await asyncio.sleep(0.02)
            if t.done:
                break
        assert t.done and t.epoch == pytest.approx(5)
        h.k.close()

    run(go())
