"""Train threo.model("letters"): a small convolutional network, built and trained with threo.nn.

    python scripts/train_letters.py                  # train on 40 writers, test on the other 20
    python scripts/train_letters.py --all-writers    # the shipped model: train on all 60

Data: UJI Pen Characters v2 (Prat, Castro, Llorens, Marzal and Vilar, 2008), CC BY 4.0,
https://doi.org/10.24432/C5FG8S. 60 people wrote every letter and digit twice on a tablet. The
strokes are downloaded once (2.2 MB) into ~/.cache/threo.

Each sample is drawn into a 28×28 picture with ``threo.ink.raster``, the same code the app uses
for what you draw, after a random distortion (rotation, slant, stretch, a smooth warp and jitter)
that is new every epoch, so the network sees thousands of variations of 40 people's writing.
The weights are written as float16 to src/threo/_weights/letters.npz.
"""

from __future__ import annotations

import argparse
import io
import math
import time
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from threo import nn
from threo.ink import raster
from threo.models import LETTERS, letters_net

URL = "https://archive.ics.uci.edu/static/public/177/uji+pen+characters+version+2.zip"
CACHE = Path.home() / ".cache" / "threo" / "ujipenchars2.txt"
OUT = Path(__file__).resolve().parent.parent / "src" / "threo" / "_weights" / "letters.npz"
INDEX = {ch: i for i, ch in enumerate(LETTERS)}


def download() -> Path:
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {URL}")
        with urllib.request.urlopen(URL, timeout=60) as r:
            data = r.read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            CACHE.write_bytes(z.read("ujipenchars2.txt"))
    return CACHE


def parse(path: Path) -> list[tuple[int, str, list[np.ndarray]]]:
    """(label, writer, strokes) for every letter and digit; y points up, as on the graph."""
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()]
    out = []
    i = 0
    while i < len(lines):
        if not lines[i].startswith("WORD "):
            i += 1
            continue
        _, ch, writer = lines[i].split(None, 2)
        n = int(lines[i + 1].split()[1])
        strokes = []
        for line in lines[i + 2:i + 2 + n]:
            pts = np.array(line.split("#", 1)[1].split(), dtype=float).reshape(-1, 2)
            pts[:, 1] *= -1
            strokes.append(pts)
        i += 2 + n
        if ch in INDEX:
            out.append((INDEX[ch], writer.split("-")[0], strokes))
    return out


def distort(strokes: list[np.ndarray], rng: np.random.Generator) -> list[np.ndarray]:
    """The same letter as someone else might write it."""
    pts = np.vstack(strokes)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = float(max(hi[0] - lo[0], hi[1] - lo[1], 1e-9))
    th, slant = rng.normal(0, 0.12), rng.normal(0, 0.2)
    sx, sy = np.exp(rng.normal(0, 0.12, 2))
    A = (np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
         @ np.array([[1, slant], [0, 1]]) @ np.diag([sx, sy]))
    f = rng.uniform(0.5, 1.5, 4)  # a smooth warp: about one wave across the letter
    ph = rng.uniform(0, 2 * math.pi, 4)
    amp = rng.uniform(0, 0.06) * span
    jitter = rng.uniform(0, 0.012) * span
    out = []
    for s in strokes:
        u = (s - lo) / span
        wx = np.sin(2 * math.pi * f[0] * u[:, 1] + ph[0]) * np.cos(2 * math.pi * f[1] * u[:, 0] + ph[1])
        wy = np.sin(2 * math.pi * f[2] * u[:, 0] + ph[2]) * np.cos(2 * math.pi * f[3] * u[:, 1] + ph[3])
        warp = amp * np.column_stack([wx, wy])
        out.append((s + warp) @ A.T + rng.normal(0, jitter, s.shape))
    return out


def _render(job: tuple[list[list[np.ndarray]], int]) -> np.ndarray:
    samples, seed = job
    rng = np.random.default_rng(seed)
    return np.stack([raster(distort(st, rng)) for st in samples]).astype(np.float32)


def render(samples: list[list[np.ndarray]], seed: int, pool: ProcessPoolExecutor) -> np.ndarray:
    chunks = [samples[i:i + 2000] for i in range(0, len(samples), 2000)]
    return np.concatenate(list(pool.map(_render, [(c, seed * 1000 + j) for j, c in enumerate(chunks)])))


def scores(pred: np.ndarray, truth: np.ndarray) -> dict[str, float]:
    """Exact (62 classes), ignoring case, and the dataset authors' 35 classes (case-free, 0 = o)."""
    fold = np.array([ch.lower() for ch in LETTERS])
    paper = np.array([{"0": "o"}.get(ch, ch) for ch in fold])
    return {"exact": float(np.mean(pred == truth)),
            "case-free": float(np.mean(fold[pred] == fold[truth])),
            "35-class": float(np.mean(paper[pred] == paper[truth]))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all-writers", action="store_true", help="train on all 60 writers (no held-out test)")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--copies", type=int, default=8, help="distorted copies of each sample per epoch")
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--data", type=Path, help="ujipenchars2.txt, if you have it already")
    args = ap.parse_args()

    data = parse(args.data or download())
    train = [d for d in data if args.all_writers or d[1].startswith("trn")]
    test = [d for d in data if d[1].startswith("tst")]
    print(f"{len(data)} samples; training on {len(train)}"
          + ("" if args.all_writers else f", testing on {len(test)} from 20 other writers"))
    Xte = np.stack([raster(st) for _, _, st in test])[:, None]
    yte = np.array([lab for lab, _, _ in test])

    net = letters_net()
    print(net)
    opt = nn.Adam(net, lr=args.lr)
    rng = np.random.default_rng(0)
    base = [st for _, _, st in train] * args.copies
    labels = np.array([lab for lab, _, _ in train] * args.copies)
    with ProcessPoolExecutor() as pool:
        for epoch in range(args.epochs):
            t0 = time.time()
            X = render(base, epoch, pool)[:, None]
            t1 = time.time()
            opt.lr = 1e-4 + 0.5 * (args.lr - 1e-4) * (1 + math.cos(math.pi * epoch / args.epochs))
            order = rng.permutation(len(X))
            total = 0.0
            for k in range(0, len(order), args.batch):
                b = order[k:k + args.batch]
                total += opt.step(nn.cross_entropy(net(X[b]), labels[b])) * len(b)
            line = f"epoch {epoch + 1:2d}/{args.epochs}  loss {total / len(X):.3f}  lr {opt.lr:.5f}  " \
                   f"(drawing {t1 - t0:.0f}s, training {time.time() - t1:.0f}s)"
            if not args.all_writers:
                s = scores(net.predict(Xte).argmax(axis=1), yte)
                line += "  test: " + ", ".join(f"{k} {v:.3f}" for k, v in s.items())
            print(line, flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, **{k: v.astype(np.float16) for k, v in net.state_dict().items()})
    print(f"wrote {args.out} ({args.out.stat().st_size // 1024} KB)")
    if not args.all_writers:
        check = letters_net().load_state_dict(dict(np.load(args.out)))
        s = scores(check.predict(Xte).argmax(axis=1), yte)
        print("with float16 weights: " + ", ".join(f"{k} {v:.3f}" for k, v in s.items()))


if __name__ == "__main__":
    main()
