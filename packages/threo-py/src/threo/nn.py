"""A tiny neural-network library you can watch learn: ``threo.nn``.

Tensors with automatic gradients, layers, losses and optimizers, written in numpy and named like
PyTorch's. They are sized for live graphs: networks up to about 10^5 parameters train at
interactive speed in the browser. ``threo.nn.fit(net, X, y)`` trains one on your data in a line.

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
    "Conv2d", "MaxPool2d", "Flatten",
    "tanh", "relu", "sigmoid", "softmax",
    "mse", "bce", "cross_entropy", "accuracy", "labeled",
    "SGD", "Adam", "fit", "Training",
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
        for c in self._modules():
            if hasattr(c, "_init"):
                c._init()
        st = self.__dict__.pop("_fit", None)
        if st is not None and st.get("training") is not None:
            st["training"]._restart()  # the training in progress starts over too
        self._changed()

    def _modules(self) -> list[Module]:
        """This module and every module inside it, depth first."""
        return [self] + [m for c in self.children() for m in c._modules()]

    def named_parameters(self, prefix: str = "") -> list[tuple[str, Tensor]]:
        """``(name, tensor)`` for every parameter, named by where it is: ``layers.0.W``."""
        out: list[tuple[str, Tensor]] = []
        for key, v in vars(self).items():
            name = f"{prefix}{key}"
            if isinstance(v, Tensor) and v.requires_grad:
                out.append((name, v))
            elif isinstance(v, Module):
                out += v.named_parameters(name + ".")
            elif isinstance(v, (list, tuple)):
                for i, m in enumerate(v):
                    if isinstance(m, Module):
                        out += m.named_parameters(f"{name}.{i}.")
        return out

    def state_dict(self) -> dict[str, np.ndarray]:
        """Every weight, by name, as plain arrays: what ``save`` writes."""
        return {name: p.data.copy() for name, p in self.named_parameters()}

    def load_state_dict(self, state: Any) -> Module:
        """Set every weight from ``state`` (from ``state_dict()`` or ``np.load``). The names and
        shapes must match this network's."""
        params = dict(self.named_parameters())
        missing = sorted(set(params) - set(state))
        extra = sorted(set(state) - set(params))
        if missing or extra:
            raise ValueError(f"weights don't match this network (missing {missing or 'none'}, "
                             f"unexpected {extra or 'none'})")
        values = {}
        for name, p in params.items():  # check every weight before changing any
            value = np.array(state[name], dtype=float)
            if value.shape != p.shape:
                raise ValueError(f"{name} has shape {value.shape}, but this network needs {p.shape}")
            values[name] = value
        for name, p in params.items():
            p.data, p.grad, p.state = values[name], None, {}
        self._changed()
        return self

    def save(self, path: str) -> None:
        """Write the weights to a ``.npz`` file."""
        np.savez(path, **self.state_dict())

    def load(self, path: str) -> Module:
        """Read weights written by ``save`` into this network (built the same way)."""
        with np.load(path) as f:
            return self.load_state_dict({k: f[k] for k in f.files})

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


# --------------------------------------------------------------------------------------------
# Layers for images. Images are arrays of shape (N, C, H, W): N images, C channels (1 for
# grayscale), H rows and W columns, as in PyTorch.


def _as_images(x: Tensor, channels: int) -> Tensor:
    """Accept one image (H, W), a stack of single-channel images (N, H, W) or a batch (N, C, H, W)."""
    if x.ndim == 4:
        return x
    if x.ndim == 3:
        return x.reshape(x.shape[0], 1, *x.shape[1:]) if channels == 1 else x.reshape(1, *x.shape)
    if x.ndim == 2 and channels == 1:
        return x.reshape(1, 1, *x.shape)
    raise ValueError(f"expected images shaped (N, {channels}, H, W), got shape {x.shape}")


def _patches(xp: np.ndarray, k: int, stride: int, oh: int, ow: int) -> np.ndarray:
    """Every k×k patch of ``xp`` (N, C, H, W) as the columns of a (C·k·k, N·oh·ow) matrix.

    The copy runs along image rows (the last axis), which numpy does far faster than copying
    the k values of each patch row at a time."""
    n, c = xp.shape[:2]
    s = xp.strides
    view = np.lib.stride_tricks.as_strided(
        xp, shape=(c, k, k, n, oh, ow), strides=(s[1], s[2], s[3], s[0], s[2] * stride, s[3] * stride),
        writeable=False)
    return np.ascontiguousarray(view).reshape(c * k * k, n * oh * ow)


class Conv2d(Module):
    """A convolution: slides ``out_channels`` filters of size ``kernel``×``kernel`` over images
    with ``in_channels`` channels. ``padding`` adds that many rows and columns of zeros around each
    image (``padding=kernel // 2`` keeps the size), and ``stride`` skips positions.

    Takes images shaped (N, C, H, W), or (N, H, W) and (H, W) when there is one channel, and
    gives (N, out_channels, H', W'). The filters are in ``W`` (out, in, kernel, kernel).
    """

    def __init__(self, in_channels: int, out_channels: int, kernel: int = 3, stride: int = 1, padding: int = 0):
        self.c_in, self.c_out, self.k = int(in_channels), int(out_channels), int(kernel)
        self.stride, self.padding = int(stride), int(padding)
        if min(self.c_in, self.c_out, self.k, self.stride) < 1 or self.padding < 0:
            raise ValueError("Conv2d needs positive channels, kernel and stride, and padding ≥ 0")
        self.W = Tensor(np.zeros((self.c_out, self.c_in, self.k, self.k)), requires_grad=True)
        self.b = Tensor(np.zeros(self.c_out), requires_grad=True)
        self._init()

    def _init(self) -> None:
        rng = _rng.generator()
        bound = math.sqrt(3 / (self.c_in * self.k * self.k))
        self.W.data = rng.uniform(-bound, bound, self.W.shape)
        self.b.data = np.zeros(self.c_out)
        for p in (self.W, self.b):
            p.grad, p.state = None, {}

    def forward(self, x: Tensor) -> Tensor:
        x = _as_images(x, self.c_in)
        n, c, h, w = x.shape
        if c != self.c_in:
            raise ValueError(f"Conv2d expects {self.c_in} channels, got {c}")
        k, s, p = self.k, self.stride, self.padding
        xp = np.pad(x.data, ((0, 0), (0, 0), (p, p), (p, p))) if p else x.data
        oh, ow = (h + 2 * p - k) // s + 1, (w + 2 * p - k) // s + 1
        if oh < 1 or ow < 1:
            raise ValueError(f"{h}×{w} images are smaller than the {k}×{k} filters")
        cols = _patches(xp, k, s, oh, ow)
        Wm = self.W.data.reshape(self.c_out, -1)
        out = (Wm @ cols + self.b.data[:, None]).reshape(self.c_out, n, oh, ow).transpose(1, 0, 2, 3)

        def back(g):
            g2 = np.ascontiguousarray(g.transpose(1, 0, 2, 3)).reshape(self.c_out, -1)
            dW = (g2 @ cols.T).reshape(self.W.shape)
            db = g2.sum(axis=1)
            if not x.requires_grad:
                return None, dW, db
            if s == 1 and p <= k - 1:
                # the input's gradient is the output's gradient convolved with the flipped filters
                q = k - 1 - p
                gp = np.pad(g, ((0, 0), (0, 0), (q, q), (q, q))) if q else np.ascontiguousarray(g)
                Wf = self.W.data[:, :, ::-1, ::-1].transpose(1, 0, 2, 3).reshape(c, -1)
                dx = Wf @ _patches(gp, k, 1, h, w)
                return dx.reshape(c, n, h, w).transpose(1, 0, 2, 3), dW, db
            dcols = (Wm.T @ g2).reshape(c, k, k, n, oh, ow)
            dxp = np.zeros(xp.shape)
            for i in range(k):
                for j in range(k):
                    dxp[:, :, i:i + s * oh:s, j:j + s * ow:s] += dcols[:, i, j].transpose(1, 0, 2, 3)
            return (dxp[:, :, p:p + h, p:p + w] if p else dxp), dW, db

        return _op(np.ascontiguousarray(out), (x, self.W, self.b), back)

    def __repr__(self) -> str:
        extra = f", stride {self.stride}" if self.stride != 1 else ""
        extra += f", padding {self.padding}" if self.padding else ""
        return f"Conv2d({self.c_in} → {self.c_out}, {self.k}×{self.k}{extra})"


class MaxPool2d(Module):
    """Shrinks images by keeping the largest value in each ``size``×``size`` block (rows and
    columns that don't fill a block are dropped)."""

    def __init__(self, size: int = 2):
        self.size = int(size)
        if self.size < 1:
            raise ValueError("MaxPool2d needs a size ≥ 1")

    def forward(self, x: Tensor) -> Tensor:
        x = _as_images(x, 1) if x.ndim < 4 else x
        n, c, h, w = x.shape
        k = self.size
        oh, ow = h // k, w // k
        # the k×k values of each block, as k*k shifted views (much faster than a strided max)
        parts = [x.data[:, :, i:oh * k:k, j:ow * k:k] for i in range(k) for j in range(k)]
        out = parts[0].copy()
        for part in parts[1:]:
            np.maximum(out, part, out=out)

        def back(g):
            dx = np.zeros(x.shape)
            taken = np.zeros(out.shape, dtype=bool)
            for idx, part in enumerate(parts):
                i, j = divmod(idx, k)
                hit = (part == out) & ~taken  # the first largest value in each block gets the gradient
                taken |= hit
                dx[:, :, i:oh * k:k, j:ow * k:k] = g * hit
            return (dx,)

        return _op(out, (x,), back)

    def __repr__(self) -> str:
        return f"MaxPool2d({self.size})"


class Flatten(Module):
    """Turns each image (or any array per sample) into one row of numbers, ready for ``Linear``."""

    def forward(self, x: Tensor) -> Tensor:
        return x.reshape(x.shape[0], -1)

    def __repr__(self) -> str:
        return "Flatten()"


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


# --------------------------------------------------------------------------------------------
# Training in one line

#: ``Training.losses`` keeps at most this many entries: past it, neighbouring ones are averaged
_MAX_LOSSES = 1000


def _plain(v: Any) -> np.ndarray:
    if hasattr(v, "_threo_value"):
        v = v._threo_value()
    return np.asarray(_raw(v))


def _new_history() -> dict:
    return {"steps": 0, "seen": 0, "losses": [], "at": [], "every": 1, "acc": [0.0, 0], "recent": [],
            "training": None}


class Training(Observable):
    """A network learning from data, made by :func:`fit`. Inside 3odesic it trains a little every
    frame, with play/pause controls on its cell; cells that read it (or the network) follow along.

    ``loss`` and ``accuracy`` cover the last pass through the data, ``losses`` is the whole
    history (``curve`` the same against epochs, for ``threo.plot(training.curve, connect=True)``),
    and ``predict(x)`` answers in the data's own labels.
    """

    def __init__(self, model: Module, X: np.ndarray, y: np.ndarray, loss: Callable, kind: str,
                 opt: _Optimizer, batch: int, epochs: float | None, classes: list | None, seed: int):
        self.model, self.X, self.y = model, X, y
        self.loss_fn, self.kind, self.opt = loss, kind, opt
        self.batch = max(1, min(int(batch), len(X)))
        self.epochs = None if epochs is None else float(epochs)
        self.classes = classes
        self._seed = seed
        self.loop = None
        # the history lives on the network, so a re-run cell (a slider moved, a point dragged)
        # carries on from where it was, as the optimizer's state does; reset() starts it over
        st = model.__dict__.get("_fit")
        if st is None:
            st = model.__dict__["_fit"] = _new_history()
        st["training"] = self
        self._st = st
        self._start = st["seen"]  # epochs counts from here: new data trains again
        self._order: tuple[int, np.ndarray] | None = None

    def _restart(self) -> None:
        """The network was reset: start the history and the epochs over, and train again if
        this had finished."""
        self._st = self.model.__dict__["_fit"] = _new_history()
        self._st["training"] = self
        self._start = 0
        self._order = None
        if self.loop is not None and self.loop.finished:
            self.loop.play()
        self._changed()

    # -- what it knows

    @property
    def steps(self) -> int:
        """Training steps taken (one batch each)."""
        return self._st["steps"]

    @property
    def epoch(self) -> float:
        """Passes through the data so far (fractional mid-pass)."""
        return self._st["seen"] / max(len(self.X), 1)

    @property
    def losses(self) -> list[float]:
        """The loss after every step (once there are many, each entry averages a few steps)."""
        return list(self._st["losses"])

    @property
    def curve(self) -> np.ndarray:
        """``losses`` against epochs, as rows ``(epoch, loss)``: plot it with ``connect=True``."""
        st = self._st
        if not st["losses"]:
            return np.zeros((0, 2))
        return np.column_stack([np.asarray(st["at"], dtype=float) / max(len(self.X), 1), st["losses"]])

    def _window(self) -> list[tuple[float, int, int]]:
        return self._st["recent"]

    @property
    def loss(self) -> float | None:
        """The average loss over the last pass through the data (None before the first step)."""
        w = self._window()
        n = sum(k for _, _, k in w)
        return sum(v * k for v, _, k in w) / n if n else None

    @property
    def accuracy(self) -> float | None:
        """For labels, the fraction it got right over the last pass through the data, as it
        trained on them (None for numbers, and before the first step)."""
        if self.kind == "mse":
            return None
        w = self._window()
        n = sum(k for _, _, k in w)
        return sum(c for _, c, _ in w) / n if n else None

    @property
    def done(self) -> bool:
        """It has trained the ``epochs`` it was asked for (never, without ``epochs``)."""
        return self.epochs is not None and self._st["seen"] - self._start >= self.epochs * len(self.X) - 1e-9

    def predict(self, x: Any) -> Any:
        """The network's answer for ``x``: a label (or a list of them) when it learned labels,
        else its output."""
        x = _plain(x)
        one = x.shape == self.X.shape[1:]
        out = self.model.predict(x[None] if one else x)
        if self.kind == "mse":
            if not one:
                return out
            return float(out[0].reshape(-1)[0]) if out[0].size == 1 else out[0]
        idx = (out.reshape(-1) > 0).astype(int) if self.kind == "bce" else out.argmax(axis=-1)
        labels = [self.classes[i] if self.classes is not None else int(i) for i in idx]
        return labels[0] if one else labels

    def probabilities(self, x: Any) -> np.ndarray:
        """How sure it is of each class, for one sample (or a row per sample)."""
        x = _plain(x)
        one = x.shape == self.X.shape[1:]
        out = self.model.predict(x[None] if one else x)
        if self.kind == "mse":
            raise ValueError("this network learned numbers, not labels: use predict(x)")
        p = np.column_stack([1 - _sigmoid(out.reshape(-1)), _sigmoid(out.reshape(-1))]) \
            if self.kind == "bce" else softmax(out)
        return p[0] if one else p

    # -- learning

    def step(self) -> float:
        """Train on one batch. Returns its loss."""
        st, n = self._st, len(self.X)
        pos, which = st["seen"] % n, st["seen"] // n
        if self._order is None or self._order[0] != which:
            self._order = (which, np.random.default_rng([self._seed, which]).permutation(n))
        idx = self._order[1][pos:pos + self.batch]
        xb, yb = self.X[idx], self.y[idx]
        out = self.model(xb)
        L = self.loss_fn(out, yb)
        value = self.opt.step(L)
        right = 0
        if self.kind != "mse":
            o = out.data
            guess = (o.reshape(-1) > 0).astype(int) if self.kind == "bce" else o.argmax(axis=-1)
            right = int(np.sum(guess == yb.reshape(-1).astype(int)))
        st["steps"] += 1
        st["seen"] += len(idx)
        rec = st["recent"]
        rec.append((value, right, len(idx)))
        while len(rec) > 1 and sum(k for _, _, k in rec) - rec[0][2] >= n:
            rec.pop(0)
        acc = st["acc"]
        acc[0] += value
        acc[1] += 1
        if acc[1] >= st["every"]:
            st["losses"].append(acc[0] / acc[1])
            st["at"].append(st["seen"])
            acc[0], acc[1] = 0.0, 0
            if len(st["losses"]) >= 2 * _MAX_LOSSES:
                ls = st["losses"]
                st["losses"] = [(a + b) / 2 for a, b in zip(ls[::2], ls[1::2])]
                st["at"] = st["at"][1::2]
                st["every"] *= 2
        return value

    def run(self, epochs: float = 1) -> Training:
        """Train for ``epochs`` more passes through the data, right away."""
        goal = self._st["seen"] + epochs * len(self.X)
        while self._st["seen"] < goal - 1e-9:
            self.step()
        self._changed()
        return self

    def _frame(self, budget: float) -> bool:
        import time

        end = time.perf_counter() + budget
        while not self.done:
            self.step()
            if time.perf_counter() >= end:
                break
        self._changed()
        return not self.done

    def __repr__(self) -> str:
        bits = [f"epoch {self.epoch:.1f}"]
        if self.loss is not None:
            bits.append(f"loss {self.loss:.3g}")
        if self.accuracy is not None:
            bits.append(f"accuracy {self.accuracy:.0%}")
        return f"Training({', '.join(bits)})"


def _loss_for(loss: Any, y: np.ndarray, n_out: int, classes: list | None) -> tuple[Callable, str]:
    """The loss to train with, and what kind it is: ``cross_entropy``, ``bce`` or ``mse``."""
    named = {"cross_entropy": cross_entropy, "bce": bce, "mse": mse}
    if callable(loss):
        kind = next((k for k, f in named.items() if f is loss), "mse")
        return loss, kind
    if loss not in (None, "auto"):
        if loss not in named:
            raise ValueError(f"loss must be 'auto', 'cross_entropy', 'bce', 'mse' or a function, not {loss!r}")
        return named[loss], loss
    labels = classes is not None or (y.ndim == 1 and np.all(np.isfinite(y)) and np.all(y == np.round(y))
                                     and y.min(initial=0) >= 0)
    if labels and n_out > 1:
        return cross_entropy, "cross_entropy"
    if labels and n_out == 1 and set(np.unique(y).tolist()) <= {0, 1}:
        return bce, "bce"
    return mse, "mse"


def fit(model: Module, X: Any, y: Any, *, lr: float = 0.01, batch: int = 32, epochs: float | None = None,
        loss: Any = "auto", optimizer: _Optimizer | None = None, fps: float = 30,
        autoplay: bool = True) -> Training:
    """Train ``model`` on inputs ``X`` and answers ``y``, and return the :class:`Training`.

    ``y`` can be numbers (it learns to output them) or labels: class numbers, or any names
    (``"cat"``, ``"dog"``), with one network output per class. The loss is picked to suit: cross-
    entropy for classes, ``bce`` for 0/1 with one output, else mean squared error. It trains with
    Adam on shuffled batches of ``batch`` samples.

    Inside 3odesic it trains live (a little every frame) with play/pause controls on the cell,
    for ``epochs`` passes through the data or until paused. When the data changes (a point
    dragged, a slider moved) the cell re-runs and carries on from the network's current weights,
    as long as the network is made in another cell. In a script it trains
    ``epochs`` passes (default 10) before returning.
    """
    if not isinstance(model, Module):
        raise TypeError(f"fit trains a threo.nn network (like threo.nn.MLP), not {type(model).__name__}")
    X = np.asarray(_plain(X), dtype=float)
    labels = _plain(y)
    if X.ndim == 0 or len(X) == 0:
        raise ValueError("there's no data to train on yet: X is empty")
    if len(labels) != len(X):
        raise ValueError(f"X has {len(X)} samples but y has {len(labels)} answers: they must match")
    classes = None
    if labels.dtype.kind in "OUSb":
        classes = sorted(set(labels.tolist()), key=str)
        index = {c: i for i, c in enumerate(classes)}
        y_arr = np.array([index[v] for v in labels.tolist()], dtype=float)
    else:
        y_arr = labels.astype(float)
    with no_grad():
        out = model(X[:1]).data
    n_out = out.shape[-1] if out.ndim > 1 else 1
    loss_fn, kind = _loss_for(loss, y_arr, n_out, classes)
    if classes is not None and kind != "cross_entropy" and not (kind == "bce" and len(classes) <= 2):
        raise ValueError(f"the data has {len(classes)} classes but the network has {n_out} output(s): "
                         f"make its last layer {len(classes)} wide")
    if kind == "cross_entropy":
        k = len(classes) if classes is not None else int(y_arr.max()) + 1
        if classes is not None and k != n_out:
            raise ValueError(f"the data has {k} labels ({', '.join(map(str, classes))}) but the network has "
                             f"{n_out} outputs: make its last layer {k} wide, one output per label")
        if k > n_out:
            raise ValueError(f"the data has {k} classes but the network has {n_out} outputs: "
                             f"make its last layer {k} wide")
    elif kind == "bce" and n_out != 1:
        raise ValueError(f"bce needs a network with one output, and this one has {n_out}")
    elif kind == "mse":
        width = 1 if y_arr.ndim == 1 else y_arr.shape[-1]
        if width != n_out:
            raise ValueError(f"each answer has {width} number(s) but the network has {n_out} outputs")
    opt = optimizer if optimizer is not None else Adam(model, lr=lr)
    seed = int(_rng.generator().integers(2**31))
    t = Training(model, X, y_arr, loss_fn, kind, opt, batch, epochs, classes, seed)

    from ._runtime import RT

    if RT.kernel is None:
        return t.run(10 if epochs is None else float(epochs))

    from .dynamics import loop

    budget = min(0.6 / max(float(fps), 1.0), 0.05)

    def train():
        return t._frame(budget)

    loop(train, fps=fps, autoplay=autoplay)
    t.loop = train.loop  # type: ignore[attr-defined]
    t.loop.follows = (model, t, opt)
    return t
