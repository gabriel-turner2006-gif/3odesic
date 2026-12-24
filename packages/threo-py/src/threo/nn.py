"""Small neural networks you can watch learn: ``threo.nn``.

Tensors with automatic gradients, layers, losses and optimizers, written in numpy and named like
PyTorch's. They are sized for live graphs: networks up to about 10^5 parameters train at
interactive speed in the browser.

Two things make training feel live in 3odesic:

* **A model is observable.** Every optimizer step redraws ``threo.plot(model)`` and re-runs the
  cells that read the model (a live loss or accuracy).
* **Training state lives with the model.** An optimizer keeps its state on the parameters, so
  re-running ``opt = threo.nn.Adam(net, lr=lr)`` (a slider moved) carries on where it was, and
  editing the data (a point dragged) doesn't reset the network: it keeps learning from its
  current weights.

Example::

    net = threo.nn.MLP([2, 16, 16, 1])
    opt = threo.nn.Adam(net, lr=0.03)

    @threo.loop
    def train():
        opt.step(threo.nn.bce(net(X), y))

    threo.plot(net)          # the region the network calls class 1
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from typing import Any

import numpy as np

from . import _rng
from .functions import Fn
from .observable import Observable

__all__ = [
    "Tensor", "tensor", "no_grad", "grad",
    "Module", "Linear", "Sequential", "MLP", "Tanh", "ReLU", "Sigmoid",
    "tanh", "relu", "sigmoid", "softmax",
    "mse", "bce", "cross_entropy", "accuracy", "labeled",
    "SGD", "Adam",
]

_GRAD = [True]


class no_grad:
    """``with threo.nn.no_grad():`` runs code without recording gradients (faster)."""

    def __enter__(self):
        self._prev = _GRAD[0]
        _GRAD[0] = False

    def __exit__(self, *exc):
        _GRAD[0] = self._prev


# --------------------------------------------------------------------------------------------
# Tensors


class Tensor:
    """A numpy array that records the operations done to it, so ``loss.backward()`` can fill in
    ``.grad`` for every tensor created with ``requires_grad=True``."""

    __array_priority__ = 100
    __slots__ = ("data", "grad", "requires_grad", "state", "_parents", "_back")

    def __init__(self, data: Any, requires_grad: bool = False, _parents: tuple = (), _back: Callable | None = None):
        self.data = np.asarray(data.data if isinstance(data, Tensor) else data, dtype=float)
        self.grad: np.ndarray | None = None
        self.requires_grad = requires_grad
        self.state: dict[str, Any] = {}  # optimizer state, kept across re-runs
        self._parents = _parents
        self._back = _back

    # -- numpy-like surface ---------------------------------------------------------------
    shape = property(lambda self: self.data.shape)
    ndim = property(lambda self: self.data.ndim)
    size = property(lambda self: self.data.size)
    T = property(lambda self: self.transpose())

    def __len__(self) -> int:
        return len(self.data)

    def __array__(self, dtype=None, copy=None):
        return self.data if dtype is None else self.data.astype(dtype)

    def __float__(self) -> float:
        return float(self.data)

    def item(self) -> float:
        return self.data.item()

    def numpy(self) -> np.ndarray:
        return self.data

    def __repr__(self) -> str:
        body = np.array2string(self.data, precision=4, threshold=12)
        return f"tensor({body}{', requires_grad' if self.requires_grad else ''})"

    # -- arithmetic -----------------------------------------------------------------------
    def __add__(self, o):
        o = tensor(o)
        return _op(self.data + o.data, (self, o), lambda g: (_unb(g, self.shape), _unb(g, o.shape)))

    __radd__ = __add__

    def __sub__(self, o):
        o = tensor(o)
        return _op(self.data - o.data, (self, o), lambda g: (_unb(g, self.shape), _unb(-g, o.shape)))

    def __rsub__(self, o):
        return tensor(o) - self

    def __neg__(self):
        return _op(-self.data, (self,), lambda g: (-g,))

    def __mul__(self, o):
        o = tensor(o)
        return _op(self.data * o.data, (self, o),
                   lambda g: (_unb(g * o.data, self.shape), _unb(g * self.data, o.shape)))

    __rmul__ = __mul__

    def __truediv__(self, o):
        o = tensor(o)
        return _op(self.data / o.data, (self, o),
                   lambda g: (_unb(g / o.data, self.shape), _unb(-g * self.data / o.data**2, o.shape)))

    def __rtruediv__(self, o):
        return tensor(o) / self

    def __pow__(self, o):
        o = tensor(o)
        out = self.data**o.data

        def back(g):
            ga = g * o.data * self.data ** (o.data - 1)
            gb = g * out * np.log(np.where(self.data > 0, self.data, 1.0)) if o.requires_grad else None
            return _unb(ga, self.shape), (None if gb is None else _unb(gb, o.shape))

        return _op(out, (self, o), back)

    def __rpow__(self, o):
        return tensor(o) ** self

    def __matmul__(self, o):
        o = tensor(o)
        a, b = self.data, o.data

        def back(g):
            a2, b2 = np.atleast_2d(a), b.reshape(-1, 1) if b.ndim == 1 else b
            g2 = g.reshape(a2.shape[0], b2.shape[1])
            return (g2 @ b2.T).reshape(a.shape), (a2.T @ g2).reshape(b.shape)

        return _op(a @ b, (self, o), back)

    def __rmatmul__(self, o):
        return tensor(o) @ self

    # comparisons give plain boolean arrays (no gradient flows through a comparison)
    def __lt__(self, o):
        return self.data < _raw(o)

    def __le__(self, o):
        return self.data <= _raw(o)

    def __gt__(self, o):
        return self.data > _raw(o)

    def __ge__(self, o):
        return self.data >= _raw(o)

    __hash__ = object.__hash__

    # -- shape ------------------------------------------------------------------------------
    def __getitem__(self, idx):
        def back(g):
            z = np.zeros_like(self.data)
            np.add.at(z, idx, g)
            return (z,)

        return _op(self.data[idx], (self,), back)

    def reshape(self, *shape):
        return _op(self.data.reshape(*shape), (self,), lambda g: (g.reshape(self.shape),))

    def transpose(self):
        return _op(self.data.T, (self,), lambda g: (g.T,))

    def sum(self, axis=None, keepdims=False, **_):
        def back(g):
            if axis is not None and not keepdims:
                g = np.expand_dims(g, axis)
            return (np.broadcast_to(g, self.shape).copy(),)

        return _op(self.data.sum(axis=axis, keepdims=keepdims), (self,), back)

    def mean(self, axis=None, keepdims=False, **_):
        n = self.data.size if axis is None else np.prod([self.shape[a] for a in np.atleast_1d(axis)])
        return self.sum(axis=axis, keepdims=keepdims) / float(n)

    # -- elementwise functions ------------------------------------------------------------
    def exp(self):
        out = np.exp(self.data)
        return _op(out, (self,), lambda g: (g * out,))

    def log(self):
        return _op(np.log(self.data), (self,), lambda g: (g / self.data,))

    def sqrt(self):
        out = np.sqrt(self.data)
        return _op(out, (self,), lambda g: (g / (2 * out),))

    def sin(self):
        return _op(np.sin(self.data), (self,), lambda g: (g * np.cos(self.data),))

    def cos(self):
        return _op(np.cos(self.data), (self,), lambda g: (-g * np.sin(self.data),))

    def abs(self):
        return _op(np.abs(self.data), (self,), lambda g: (g * np.sign(self.data),))

    def tanh(self):
        if not _GRAD[0]:
            # predicting (drawing a network's region): this form is ~2.5x faster than np.tanh in
            # the browser and exact to ~1e-16
            with np.errstate(over="ignore"):
                return Tensor(1 - 2 / (np.exp(2 * self.data) + 1))
        out = np.tanh(self.data)
        return _op(out, (self,), lambda g: (g * (1 - out**2),))

    def relu(self):
        return _op(np.maximum(self.data, 0), (self,), lambda g: (g * (self.data > 0),))

    def sigmoid(self):
        out = _sigmoid(self.data)
        return _op(out, (self,), lambda g: (g * out * (1 - out),))

    # numpy functions on tensors (np.sin(t), threo.exp(t), np.sum(t) …) keep the gradient
    def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
        if method != "__call__" or kwargs.get("out") is not None:
            return NotImplemented
        if ufunc in _UNARY and len(inputs) == 1:
            return _UNARY[ufunc](inputs[0])
        if ufunc in _BINARY and len(inputs) == 2:
            return getattr(tensor(inputs[0]), _BINARY[ufunc])(inputs[1])
        out = ufunc(*[_raw(i) for i in inputs], **kwargs)
        # comparisons and rounding give values with no gradient; anything else would silently lose it
        if _GRAD[0] and np.asarray(out).dtype.kind == "f" and ufunc not in _FLAT and any(
                isinstance(i, Tensor) and i.requires_grad for i in inputs):
            raise TypeError(f"threo.nn can't differentiate np.{ufunc.__name__} yet")
        return out

    # -- gradients ----------------------------------------------------------------------------
    def backward(self, grad: Any = None) -> None:
        """Fill in ``.grad`` for every tensor this one was computed from (``requires_grad``)."""
        if grad is None:
            if self.data.size != 1:
                raise ValueError("backward() needs a single number, such as a loss (try .sum() or .mean())")
            grad = np.ones_like(self.data)
        order: list[Tensor] = []
        seen: set[int] = set()
        stack: list[tuple[Tensor, bool]] = [(self, False)]
        while stack:
            node, finished = stack.pop()
            if finished:
                order.append(node)
                continue
            if id(node) in seen:
                continue
            seen.add(id(node))
            stack.append((node, True))
            stack.extend((p, False) for p in node._parents if p.requires_grad and id(p) not in seen)
        grads = {id(self): np.asarray(grad, dtype=float)}
        for node in reversed(order):
            g = grads.pop(id(node), None)
            if g is None:
                continue
            if node._back is None:  # a leaf: a parameter or an input you asked about
                node.grad = g if node.grad is None else node.grad + g
                continue
            for p, gp in zip(node._parents, node._back(g)):
                if gp is not None and p.requires_grad:
                    grads[id(p)] = grads[id(p)] + gp if id(p) in grads else gp


_UNARY: dict[Any, Callable[[Tensor], Tensor]] = {
    np.exp: Tensor.exp, np.log: Tensor.log, np.sqrt: Tensor.sqrt, np.sin: Tensor.sin, np.cos: Tensor.cos,
    np.tanh: Tensor.tanh, np.absolute: Tensor.abs, np.negative: Tensor.__neg__,
    np.tan: lambda t: t.sin() / t.cos(),
    np.sinh: lambda t: (t.exp() - (-t).exp()) / 2,
    np.cosh: lambda t: (t.exp() + (-t).exp()) / 2,
    np.square: lambda t: t * t,
    np.log1p: lambda t: (t + 1).log(),
    np.arctan: lambda t: _op(np.arctan(t.data), (t,), lambda g: (g / (1 + t.data**2),)),
}
_BINARY = {np.add: "__add__", np.subtract: "__sub__", np.multiply: "__mul__", np.true_divide: "__truediv__",
           np.power: "__pow__", np.matmul: "__matmul__"}
# piecewise-constant functions: their gradient is zero, so dropping it is correct
_FLAT = {np.floor, np.ceil, np.round, np.rint, np.trunc, np.sign}


def tensor(v: Any, requires_grad: bool = False) -> Tensor:
    """``v`` as a :class:`Tensor` (tensors pass through unchanged)."""
    if isinstance(v, Tensor):
        return v
    return Tensor(np.asarray(v, dtype=float), requires_grad=requires_grad)


def _raw(v: Any) -> Any:
    return v.data if isinstance(v, Tensor) else v


def _op(out: np.ndarray, parents: tuple, back: Callable) -> Tensor:
    if _GRAD[0] and any(p.requires_grad for p in parents):
        return Tensor(out, True, parents, back)
    return Tensor(out)


def _unb(g: np.ndarray, shape: tuple) -> np.ndarray:
    """Undo numpy broadcasting: sum ``g`` back down to ``shape``."""
    if g.shape == shape:
        return g
    while g.ndim > len(shape):
        g = g.sum(axis=0)
    for i, n in enumerate(shape):
        if n == 1 and g.shape[i] != 1:
            g = g.sum(axis=i, keepdims=True)
    return g


def _sigmoid(z: np.ndarray) -> np.ndarray:
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1 / (1 + e), e / (1 + e))


def tanh(x: Any) -> Tensor:
    """tanh, keeping the gradient: squashes any number into -1…1."""
    return tensor(x).tanh()


def relu(x: Any) -> Tensor:
    """max(x, 0), keeping the gradient."""
    return tensor(x).relu()


def sigmoid(x: Any) -> Tensor:
    """1 / (1 + e^-x), keeping the gradient: squashes any number into 0…1."""
    return tensor(x).sigmoid()


def softmax(x: Any, axis: int = -1) -> np.ndarray:
    """Probabilities from scores (no gradient; use :func:`cross_entropy` to train)."""
    z = _raw(x) - np.max(_raw(x), axis=axis, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=axis, keepdims=True)


def grad(f: Callable) -> Fn:
    """The gradient of ``f``, computed exactly (automatic differentiation).

    For a function of one number, ``grad(f)(x)`` is the derivative, and it works on arrays too,
    so ``threo.plot(threo.nn.grad(f))`` draws f'. For a function of a vector it's the gradient
    vector. Write ``f`` with numpy or threo functions (``np.sin``, ``threo.exp``), not ``math``.
    """

    def g(x, *rest):
        t = Tensor(np.asarray(x, dtype=float), requires_grad=True)
        out = f(t, *rest)
        if not isinstance(out, Tensor) or not out.requires_grad:
            return np.zeros_like(t.data) if t.data.ndim else 0.0
        (out.sum() if out.size > 1 else out).backward()
        return t.grad if t.data.ndim else float(t.grad)

    name = getattr(f, "__name__", "f")
    import inspect

    try:
        g.__signature__ = inspect.signature(f)  # type: ignore[attr-defined]
    except (TypeError, ValueError):
        pass
    return Fn(g, name=f"grad({name})", derived=True)


# --------------------------------------------------------------------------------------------
# Modules


class Module(Observable):
    """A piece of a network. Calling it on data runs it; ``parameters()`` lists what it learns.

    Modules are observable: an optimizer step redraws ``threo.plot(model)`` and re-runs the cells
    that read the model.
    """

    _stable_plot = True  # what threo.plot draws depends only on the weights (see Plot.key)

    def forward(self, x: Tensor) -> Tensor:
        raise NotImplementedError

    def __call__(self, x: Any) -> Tensor:
        x = tensor(x)
        n_in = self.n_in
        if n_in == 1 and x.ndim == 1:
            x = x.reshape(-1, 1)  # a list of numbers is a column of samples
        return self.forward(x)

    def children(self) -> list[Module]:
        out = []
        for v in vars(self).values():
            if isinstance(v, Module):
                out.append(v)
            elif isinstance(v, (list, tuple)):
                out += [m for m in v if isinstance(m, Module)]
        return out

    def parameters(self) -> list[Tensor]:
        own = [v for v in vars(self).values() if isinstance(v, Tensor) and v.requires_grad]
        return own + [p for c in self.children() for p in c.parameters()]

    @property
    def num_params(self) -> int:
        return int(sum(p.size for p in self.parameters()))

    @property
    def n_in(self) -> int | None:
        for c in [self, *self.children()]:
            if isinstance(c, Linear):
                return c.n_in
        return None

    @property
    def n_out(self) -> int | None:
        for c in reversed([self, *self.children()]):
            if isinstance(c, Linear):
                return c.n_out
        return None

    def predict(self, x: Any) -> np.ndarray:
        """The model's output as a plain array (no gradients recorded)."""
        with no_grad():
            return self(x).data

    def reset(self) -> None:
        """Start learning over: fresh weights and no optimizer momentum."""
        for c in [self, *self.children()]:
            if isinstance(c, Linear):
                c._init()
        self._changed()

    def __repr__(self) -> str:
        return f"{type(self).__name__} · {self.num_params} parameters"


class Linear(Module):
    """``x @ W + b``: ``n_in`` inputs to ``n_out`` outputs."""

    def __init__(self, n_in: int, n_out: int):
        self.n_in_, self.n_out_ = int(n_in), int(n_out)
        self.W = Tensor(np.zeros((self.n_in_, self.n_out_)), requires_grad=True)
        self.b = Tensor(np.zeros(self.n_out_), requires_grad=True)
        self._init()

    def _init(self) -> None:
        # stable randomness: the same cell gives the same starting weights until you reroll
        rng = _rng.generator()
        bound = 1 / math.sqrt(self.n_in_)
        self.W.data = rng.uniform(-bound, bound, (self.n_in_, self.n_out_)) * math.sqrt(3)
        self.b.data = rng.uniform(-bound, bound, self.n_out_)
        for p in (self.W, self.b):
            p.grad, p.state = None, {}

    n_in = property(lambda self: self.n_in_)  # type: ignore[assignment]
    n_out = property(lambda self: self.n_out_)  # type: ignore[assignment]

    def forward(self, x: Tensor) -> Tensor:
        return x @ self.W + self.b

    def __repr__(self) -> str:
        return f"Linear({self.n_in_} → {self.n_out_})"


class _Act(Module):
    fn = "tanh"

    def forward(self, x: Tensor) -> Tensor:
        return getattr(x, self.fn)()

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"


class Tanh(_Act):
    """A layer that applies tanh to each value."""

    fn = "tanh"


class ReLU(_Act):
    """A layer that applies max(x, 0) to each value."""

    fn = "relu"


class Sigmoid(_Act):
    """A layer that applies the sigmoid 1 / (1 + e^-x) to each value."""

    fn = "sigmoid"


_ACTIVATIONS = {"tanh": Tanh, "relu": ReLU, "sigmoid": Sigmoid}


class Sequential(Module):
    """Layers applied one after another."""

    def __init__(self, *layers: Module):
        self.layers = list(layers)

    def forward(self, x: Tensor) -> Tensor:
        for layer in self.layers:
            x = layer(x)
        return x

    def __repr__(self) -> str:
        return f"Sequential({', '.join(map(repr, self.layers))}) · {self.num_params} parameters"


class MLP(Sequential):
    """A fully connected network: ``MLP([2, 16, 16, 1])`` has 2 inputs, two hidden layers of 16
    and one output. ``activation`` is ``"tanh"`` (default), ``"relu"`` or ``"sigmoid"``."""

    def __init__(self, sizes: Sequence[int], activation: str = "tanh"):
        sizes = [int(s) for s in sizes]
        if len(sizes) < 2:
            raise ValueError("MLP needs at least an input and an output size, e.g. MLP([2, 1])")
        if activation not in _ACTIVATIONS:
            raise ValueError(f"activation must be one of {', '.join(_ACTIVATIONS)}")
        layers: list[Module] = []
        for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
            layers.append(Linear(a, b))
            if i < len(sizes) - 2:
                layers.append(_ACTIVATIONS[activation]())
        super().__init__(*layers)
        self.sizes, self.activation = sizes, activation

    def __repr__(self) -> str:
        return f"MLP({' → '.join(map(str, self.sizes))}, {self.activation}) · {self.num_params} parameters"


# --------------------------------------------------------------------------------------------
# Losses, metrics, data


def mse(pred: Any, target: Any) -> Tensor:
    """Mean squared error."""
    pred = tensor(pred)
    t = np.asarray(_raw(target), dtype=float).reshape(pred.shape)
    return ((pred - t) ** 2).mean()


def bce(logits: Any, labels: Any) -> Tensor:
    """Binary cross-entropy for a model with one output, from raw scores (``> 0`` means class 1)
    and labels 0 or 1. Computed stably for large scores."""
    z = tensor(logits)
    y = np.asarray(_raw(labels), dtype=float).reshape(z.shape)
    zd = z.data
    n = max(zd.size, 1)
    loss = np.mean(np.maximum(zd, 0) - zd * y + np.log1p(np.exp(-np.abs(zd))))
    return _op(np.asarray(loss), (z,), lambda g: (g * (_sigmoid(zd) - y) / n,))


def cross_entropy(logits: Any, labels: Any) -> Tensor:
    """Cross-entropy for a model with one output per class, from raw scores and integer labels."""
    z = tensor(logits)
    y = np.asarray(_raw(labels)).astype(int).reshape(-1)
    p = softmax(z.data)
    n = max(len(y), 1)
    loss = -np.mean(np.log(p[np.arange(n), y] + 1e-12))

    def back(g):
        d = p.copy()
        d[np.arange(n), y] -= 1
        return (g * d / n,)

    return _op(np.asarray(loss), (z,), back)


def accuracy(model: Callable, X: Any, y: Any) -> float:
    """The fraction of ``X`` the model labels correctly (one output: score > 0 means class 1)."""
    out = model.predict(X) if isinstance(model, Module) else np.asarray(_raw(model(X)))
    y = np.asarray(_raw(y)).reshape(-1)
    guess = (out.reshape(-1) > 0).astype(int) if out.ndim == 1 or out.shape[-1] == 1 else out.argmax(axis=-1)
    return float(np.mean(guess == y)) if len(y) else 0.0


def labeled(*groups: Any) -> tuple[np.ndarray, np.ndarray]:
    """Training data from groups of points: ``X, y = labeled(A, B)`` stacks the points of A and B
    into ``X`` (one row per point) and labels them 0 and 1 in ``y``. Works with point arrays,
    lists of points and N×2 arrays, so dragging a point changes the data."""
    xs, ys = [], []
    for i, grp in enumerate(groups):
        arr = np.asarray(grp, dtype=float).reshape(-1, 2) if len(grp) else np.zeros((0, 2))
        xs.append(arr)
        ys.append(np.full(len(arr), float(i)))
    return np.vstack(xs) if xs else np.zeros((0, 2)), np.concatenate(ys) if ys else np.zeros(0)


# --------------------------------------------------------------------------------------------
# Optimizers


class _Optimizer:
    def __init__(self, model: Module | Iterable[Tensor], lr: float):
        self.model = model if isinstance(model, Module) else None
        self.params = model.parameters() if isinstance(model, Module) else list(model)
        self.lr = float(lr)

    def zero_grad(self) -> None:
        for p in self.params:
            p.grad = None

    def step(self, loss: Tensor | None = None) -> float | None:
        """One training step. With a loss: clear old gradients, backpropagate, update. Without:
        update from the gradients already computed. Returns the loss."""
        if loss is not None:
            self.zero_grad()
            loss.backward()
        for p in self.params:
            if p.grad is not None:
                self._update(p, p.grad)
        if self.model is not None:
            self.model._changed()
        return None if loss is None else float(loss.data)

    def _update(self, p: Tensor, g: np.ndarray) -> None:
        raise NotImplementedError


class SGD(_Optimizer):
    """Gradient descent, with optional ``momentum``."""

    def __init__(self, model: Module | Iterable[Tensor], lr: float = 0.1, momentum: float = 0.0):
        super().__init__(model, lr)
        self.momentum = float(momentum)

    def _update(self, p: Tensor, g: np.ndarray) -> None:
        if self.momentum:
            v = p.state.get("sgd_v")
            v = g if v is None else self.momentum * v + g
            p.state["sgd_v"] = v
            g = v
        p.data = p.data - self.lr * g

    def __repr__(self) -> str:
        return f"SGD(lr={self.lr:g}{f', momentum={self.momentum:g}' if self.momentum else ''})"


class Adam(_Optimizer):
    """Adam: gradient descent with per-parameter step sizes. Its state is stored on the
    parameters, so re-creating it (a slider moved) keeps the momentum it had built up."""

    def __init__(self, model: Module | Iterable[Tensor], lr: float = 0.01, betas: tuple[float, float] = (0.9, 0.999),
                 eps: float = 1e-8):
        super().__init__(model, lr)
        self.b1, self.b2 = (float(b) for b in betas)
        self.eps = float(eps)

    def _update(self, p: Tensor, g: np.ndarray) -> None:
        m, v, t = p.state.get("adam", (np.zeros_like(p.data), np.zeros_like(p.data), 0))
        t += 1
        m = self.b1 * m + (1 - self.b1) * g
        v = self.b2 * v + (1 - self.b2) * g * g
        p.state["adam"] = (m, v, t)
        mh = m / (1 - self.b1**t)
        vh = v / (1 - self.b2**t)
        p.data = p.data - self.lr * mh / (np.sqrt(vh) + self.eps)

    def __repr__(self) -> str:
        return f"Adam(lr={self.lr:g})"
