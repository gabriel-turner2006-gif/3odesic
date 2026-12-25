"""Pretrained networks that come with threo: ``threo.model(name)``.

``threo.model("letters")`` reads handwriting: give it a letter drawn with the pen (an ``Ink``) or a
28×28 picture and it returns a probability for each of its 62 characters (a–z, A–Z and 0–9).
``reader.read(ink)`` reads a whole word.

The letters network is a small convolutional network built with ``threo.nn`` and trained with it
on UJI Pen Characters v2 (Prat, Castro, Llorens, Marzal and Vilar, 2008; CC BY 4.0,
https://doi.org/10.24432/C5FG8S): 60 people writing every letter and digit twice. See
``scripts/train_letters.py`` in the 3odesic repository to train it again.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from . import nn

__all__ = ["Model", "model"]

LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
_WEIGHTS = Path(__file__).resolve().parent / "_weights"


def letters_net() -> nn.Sequential:
    """The letters network's layers (untrained): 28×28 pictures in, 62 scores out."""
    return nn.Sequential(
        nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),   # 16 × 14×14
        nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),  # 32 × 7×7
        nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),  # 64 × 3×3
        nn.Flatten(), nn.Linear(576, 128), nn.ReLU(), nn.Linear(128, len(LETTERS)),
    )


class Guess(NamedTuple):
    """What a model read in one letter, and how sure it is: shown as ``H 97%``, and unpacks as
    ``letter, p = guess``."""

    letter: str
    p: float

    def __repr__(self) -> str:
        return f"{self.letter} {self.p:.0%}"


class Model:
    """A pretrained network and the names of its outputs (``labels``). Calling it gives
    probabilities, one per label."""

    def __init__(self, name: str, net: nn.Module, labels: str, size: int = 28):
        self.name, self.net, self.labels, self.size = name, net, labels, size

    def _images(self, x: Any) -> np.ndarray:
        from .ink import Ink

        if isinstance(x, Ink):
            return x.image(self.size)[None]
        if isinstance(x, (list, tuple)) and x and isinstance(x[0], Ink):
            return np.stack([i.image(self.size) for i in x])
        return np.asarray(x, dtype=float)

    def __call__(self, x: Any) -> np.ndarray:
        """Probabilities for one letter (an Ink or a picture), or a row of them for a list."""
        imgs = self._images(x)
        one = imgs.ndim == 2 or (imgs.ndim == 3 and not isinstance(x, (list, tuple)) and len(imgs) == 1)
        p = nn.softmax(self.net.predict(imgs))
        return p[0] if one else p

    def guess(self, ink: Any) -> list[Guess]:
        """``(letter, probability)`` for each letter written in ``ink``, left to right: what
        ``read`` reads. Each shows as ``H 97%``."""
        from .ink import Ink

        letters = ink.letters() if isinstance(ink, Ink) else list(ink)
        if not letters:
            return []
        if self.labels != LETTERS:
            p = self(letters)
            return [Guess(self.labels[i], float(row[i])) for row, i in zip(p, p.argmax(axis=1))]
        return _read_letters(self(letters), [lt.bounds for lt in letters])

    def read(self, ink: Any) -> str:
        """The word written in ``ink``."""
        return "".join(ch for ch, _ in self.guess(ink))

    def __repr__(self) -> str:
        return f"model({self.name!r}) · {self.net.num_params} parameters, {len(self.labels)} labels"


# Letters whose capital is the same shape, only bigger: their case comes from their size.
SAME_SHAPE = "cmopsuvwxyz"
# Letters whose top shows where capitals reach, and those whose top shows the middle line.
_TALL = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789bdfhklt")
_SMALL = set("acegmnoqrsuvwxyz")


def _median(values: list[float]) -> float:
    # not np.median: its first call imports numpy.ma, a third of a second in the browser
    s = sorted(values)
    return (s[(len(s) - 1) // 2] + s[len(s) // 2]) / 2


def _read_letters(probs: np.ndarray, bounds: list[tuple[float, float, float, float]]) -> list[Guess]:
    """Choose each letter. A same-shape pair (o and O) counts as one choice, and its case comes
    from how high the letter reaches compared with the word's other letters, as a person reads
    it: up to where the capitals and tall letters reach means a capital."""
    idx = {ch: i for i, ch in enumerate(LETTERS)}
    folded = np.array(probs, dtype=float)
    for ch in SAME_SHAPE:
        folded[:, idx[ch]] += folded[:, idx[ch.upper()]]
        folded[:, idx[ch.upper()]] = 0.0
    best = folded.argmax(axis=1)
    # A word is letters or a number. A letter that could be a digit (o and 0, l and 1) is read
    # as whichever the letters the network is sure of are, when it gave that a fair chance.
    digit = np.array([ch.isdigit() for ch in LETTERS])
    is_digit = digit[best]
    other = np.array([int(np.where(digit != d, row, -1.0).argmax()) for row, d in zip(folded, is_digit)])
    rows = np.arange(len(best))
    unsure = folded[rows, other] >= 0.15 * folded[rows, best]
    digits, letters = int((is_digit & ~unsure).sum()), int((~is_digit & ~unsure).sum())
    if digits != letters:
        flip = unsure & (is_digit != (digits > letters))
        best[flip] = other[flip]
    picks: list[tuple[str, float, bool]] = []  # (letter, probability, case still open)
    for row, b in zip(folded, best):
        ch = LETTERS[int(b)]
        picks.append((ch, float(row[b]), ch in SAME_SHAPE))
    tops = [b[3] for b in bounds]
    base = _median([b[2] for b in bounds])  # about the baseline
    tall = [t for t, (ch, _, open_) in zip(tops, picks) if not open_ and ch in _TALL]
    small = [t for t, (ch, _, open_) in zip(tops, picks) if not open_ and ch in _SMALL]
    highest = max(tops)
    out: list[Guess] = []
    for top, (ch, p, open_) in zip(tops, picks):
        if open_:
            if tall:  # reaches at least 3/4 of the way up to the capitals: a capital
                capital = top - base > 0.75 * (_median(tall) - base)
            elif small:  # clearly taller than the small letters: a capital
                capital = top - base > 1.35 * (_median(small) - base)
            else:  # only same-shape letters: a capital stands well above the others
                capital = top - base > 0.85 * (highest - base) and any(
                    t - base < 0.7 * (highest - base) for t in tops)
            ch = ch.upper() if capital else ch
        out.append(Guess(ch, p))
    # I and l are the same stroke, and just as tall, so the rest of the word decides: "Hello" has
    # l's, "HILL" an I. A capital that starts the word doesn't count, and a first letter keeps the
    # network's pick unless the rest is in capitals ("In" and "long" both start that way).
    pair = {"I": "l", "l": "I"}
    for i, g in enumerate(out):
        if g.letter not in pair:
            continue
        row, alt = folded[i], pair[g.letter]
        if row[idx[alt]] < 0.3 * row[idx[g.letter]]:
            continue  # the network is sure
        rest = [o.letter for j, o in enumerate(out)
                if j != i and o.letter.isalpha() and o.letter not in pair and not (j == 0 and o.letter.isupper())]
        lower = sum(ch.islower() for ch in rest)
        upper = len(rest) - lower
        want = "l" if lower > upper else "I" if upper > lower else g.letter
        if i == 0 and want == "l":
            want = g.letter
        out[i] = Guess(want, float(row[idx["I"]] + row[idx["l"]]))  # how sure it is of the stroke
    return out


_CACHE: dict[str, Model] = {}


def model(name: str) -> Model:
    """A pretrained network that comes with threo. ``"letters"`` reads handwritten letters and
    digits."""
    if name in _CACHE:
        return _CACHE[name]
    if name != "letters":
        raise ValueError(f"no model called {name!r} (there is: 'letters')")
    net = letters_net()
    with np.load(_WEIGHTS / "letters.npz") as f:
        net.load_state_dict({k: f[k].astype(float) for k in f.files})
    m = _CACHE[name] = Model(name, net, LETTERS)
    return m
