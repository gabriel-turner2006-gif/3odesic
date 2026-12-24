"""Stable, Desmos-style randomness.

Inside 3odesic, every random call made while a cell runs is seeded from
``(global seed, cell id, call number within the cell)``. Re-running a cell (because you edited
it, or something it depends on changed) therefore draws the *same* numbers, so graphs don't
flicker as you type. The reroll button picks a new global seed.

Outside a cell (local scripts, loop callbacks, event handlers) randomness behaves normally.
"""

from __future__ import annotations

import secrets
import zlib

import numpy as np

from ._runtime import RT, current


def generator(seed: int | None = None) -> np.random.Generator:
    if seed is not None:
        return np.random.default_rng(seed)
    ctx = current()
    if ctx is not None and ctx.in_run:
        ctx.rng_counter += 1
        base = ctx.seed if ctx.seed is not None else RT.global_seed
        return np.random.default_rng([base, zlib.crc32(ctx.cell_id.encode()), ctx.rng_counter])
    return RT.rng()


def seed(n: int) -> None:
    """Fix the random seed.

    Inside a 3odesic cell this seeds the rest of that cell; elsewhere it seeds threo globally.
    """
    n = int(n)
    ctx = current()
    if ctx is not None and ctx.in_run:
        ctx.seed = n
        ctx.rng_counter = 0
    else:
        RT.global_seed = n
        RT.local_rng = np.random.default_rng(n)


def reroll() -> int:
    """Pick a fresh global seed (what the shuffle button does). Returns the new seed."""
    n = secrets.randbits(32)
    RT.global_seed = n
    RT.local_rng = np.random.default_rng(n)
    return n
