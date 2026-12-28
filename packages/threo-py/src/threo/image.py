"""Pictures on the graph: ``threo.image`` draws an array of pixels in a rectangle.

    img = threo.image(threo.unirandom(48 * 64).reshape(48, 64))   # grey noise, 64 × 48
    threo.plot(img)

    @threo.loop(fps=30)
    def animate():
        img.pixels = next_frame()   # the graph shows the new picture

Row 0 of the array is the top of the picture, as in other image tools.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .observable import Observable


class Image(Observable):
    """A picture made by :func:`threo.image`. Give ``pixels`` a new array and the graph shows it::

        img.pixels = frame

    ``extent`` is the rectangle it fills, ``(xmin, xmax, ymin, ymax)``.
    """

    def __init__(self, pixels: Any, extent: Any = None, smooth: bool = False):
        self._rgba = _to_rgba(pixels)
        self._extent = _check_extent(extent, self._rgba.shape)
        #: no extent given: one unit a pixel, so a picture of another size gets a new one
        self._extent_from_shape = extent is None
        self.smooth = bool(smooth)

    @property
    def pixels(self) -> np.ndarray:
        """The picture as a height × width × 4 array of bytes (red, green, blue, alpha). It is
        read-only: assign a whole new array to change the picture."""
        view = self._rgba.view()
        view.flags.writeable = False
        return view

    @pixels.setter
    def pixels(self, value: Any) -> None:
        rgba = _to_rgba(value)
        if self._extent_from_shape and rgba.shape[:2] != self._rgba.shape[:2]:
            self._extent = _check_extent(None, rgba.shape)
        self._rgba = rgba
        self._changed()

    def set(self, pixels: Any) -> Image:
        """Show a new picture (the same as assigning ``img.pixels``)."""
        self.pixels = pixels
        return self

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """The rectangle the picture fills: ``(xmin, xmax, ymin, ymax)``."""
        return self._extent

    @extent.setter
    def extent(self, value: Any) -> None:
        self._extent = _check_extent(value, self._rgba.shape)
        self._extent_from_shape = value is None
        self._changed()

    @property
    def width(self) -> int:
        """Pixels across."""
        return int(self._rgba.shape[1])

    @property
    def height(self) -> int:
        """Pixels down."""
        return int(self._rgba.shape[0])

    def __repr__(self) -> str:
        return f"image({self.width}×{self.height})"


def image(pixels: Any, extent: Any = None, smooth: bool = False) -> Image:
    """A picture made of pixels, for ``threo.plot``.

    ``pixels`` is a height × width array: numbers for grey, or a last axis of 3 (red, green,
    blue) or 4 (with alpha, the opacity). Floats run from 0 to 1 and integers from 0 to 255;
    NaN is a transparent pixel. Row 0 is the top of the picture.

    ``extent=(xmin, xmax, ymin, ymax)`` is the rectangle it fills on the graph; by default each
    pixel is 1 unit square, with the bottom-left corner at the origin. Pixels stay sharp squares
    when zoomed in; ``smooth=True`` blends them instead.

    Assign ``img.pixels = new_array`` to change the picture, for example in a ``threo.loop``.
    """
    return Image(pixels, extent, smooth)


def _to_rgba(pixels: Any) -> np.ndarray:
    """Any accepted picture as a contiguous height × width × 4 array of uint8."""
    if isinstance(pixels, Image):
        return pixels._rgba.copy()
    a = np.asarray(pixels)
    if a.dtype == object:
        raise TypeError("an image is an array of numbers (height × width, or height × width × 3 or 4)")
    if a.ndim == 2:
        a = a[:, :, None]
    if a.ndim != 3 or a.shape[2] not in (1, 3, 4):
        raise ValueError(f"an image is height × width (grey), × 3 (RGB) or × 4 (RGBA), not {a.shape}")
    if a.shape[0] == 0 or a.shape[1] == 0:
        raise ValueError("an image needs at least one pixel")
    if a.dtype == np.uint8:
        b = a
        missing = None
    elif a.dtype == np.bool_:
        b = a.astype(np.uint8) * 255
        missing = None
    elif np.issubdtype(a.dtype, np.integer):
        b = np.clip(a, 0, 255).astype(np.uint8)
        missing = None
    else:
        f = a.astype(float)
        missing = np.isnan(f).any(axis=2)
        b = (np.clip(np.nan_to_num(f, nan=0.0), 0.0, 1.0) * 255 + 0.5).astype(np.uint8)
    h, w, c = b.shape
    out = np.empty((h, w, 4), dtype=np.uint8)
    if c == 1:
        out[:, :, :3] = b
        out[:, :, 3] = 255
    elif c == 3:
        out[:, :, :3] = b
        out[:, :, 3] = 255
    else:
        out[:] = b
    if missing is not None and missing.any():
        out[missing] = 0
    return out


def _check_extent(extent: Any, shape: tuple) -> tuple[float, float, float, float]:
    if extent is None:
        return (0.0, float(shape[1]), 0.0, float(shape[0]))
    try:
        xmin, xmax, ymin, ymax = (float(v) for v in extent)
    except (TypeError, ValueError):
        raise TypeError("extent is (xmin, xmax, ymin, ymax): four numbers") from None
    if not all(np.isfinite([xmin, xmax, ymin, ymax])):
        raise ValueError("extent needs finite numbers")
    if xmax <= xmin or ymax <= ymin:
        raise ValueError("extent: need xmin < xmax and ymin < ymax")
    return (xmin, xmax, ymin, ymax)
