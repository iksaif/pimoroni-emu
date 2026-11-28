"""Minimal reimplementation of the ``hitherdither`` dithering library.

``hitherdither`` (https://github.com/hbldh/hitherdither) is not on PyPI and
depends on numpy. The Inky ``7color/advanced/dither.py`` example uses it to
dither a photo onto the panel's palette. This mock implements the parts that
example (and its commented-out alternatives) reference:

- ``hitherdither.palette.Palette``
- ``hitherdither.ordered.bayer.bayer_dithering``
- ``hitherdither.ordered.cluster.cluster_dot_dithering``
- ``hitherdither.ordered.yliluoma.yliluomas_1_ordered_dithering``
  (approximated with Bayer ordered dithering)
- ``hitherdither.diffusion.error_diffusion_dithering``

Everything works with Pillow alone; numpy is used when available for speed.
All dithering functions return a ``P`` mode ``PIL.Image`` using the palette.
"""

from __future__ import annotations

import sys
import types

from PIL import Image

from emulator.mocks.base import trace_log

try:  # numpy is optional
    import numpy as _np
except ImportError:  # pragma: no cover - exercised when numpy is absent
    _np = None

__version__ = "0.1.6"


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

def _to_rgb_tuple(c) -> tuple[int, int, int]:
    if isinstance(c, int) or (_np is not None and isinstance(c, _np.integer)):
        c = int(c)
        return ((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF)
    r, g, b = (int(v) for v in list(c)[:3])
    return (r, g, b)


def _image_rgb_pixels(image) -> tuple[list, int, int]:
    """Return (flat list of (r, g, b), width, height) for a PIL image or array."""
    if not isinstance(image, Image.Image):
        if _np is None:
            raise TypeError("expected a PIL.Image (numpy not available)")
        image = Image.fromarray(_np.asarray(image).astype("uint8"))
    image = image.convert("RGB")
    w, h = image.size
    getter = getattr(image, "get_flattened_data", None) or image.getdata  # Pillow >= 12.1 renamed it
    return list(getter()), w, h


class Palette:
    """A set of RGB colours. Accepts uint24 ints, (r, g, b) tuples or an Nx3 array."""

    def __init__(self, data):
        if _np is not None and isinstance(data, _np.ndarray) and data.ndim == 2:
            data = data.tolist()
        self.colours: list[tuple[int, int, int]] = [_to_rgb_tuple(c) for c in data]
        if not self.colours:
            raise ValueError("palette is empty")
        self.hex = ["#{:02x}{:02x}{:02x}".format(*c) for c in self.colours]

    def __len__(self) -> int:
        return len(self.colours)

    def __iter__(self):
        return iter(self.colours)

    def __getitem__(self, item):
        return self.colours[item]

    def __repr__(self) -> str:
        return f"Palette({self.hex})"

    # -- nearest colour --------------------------------------------------

    def _nearest_index(self, r: float, g: float, b: float) -> int:
        best, best_d = 0, float("inf")
        for i, (pr, pg, pb) in enumerate(self.colours):
            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if d < best_d:
                best, best_d = i, d
        return best

    def _nearest_indices_np(self, arr):
        """arr: (..., 3) float array -> (...) index array."""
        pal = _np.asarray(self.colours, dtype=_np.float64)
        flat = _np.asarray(arr, dtype=_np.float64).reshape(-1, 3)
        out = _np.empty(flat.shape[0], dtype=_np.intp)
        step = 65536  # bound the (N, P, 3) temporary
        for s in range(0, flat.shape[0], step):
            chunk = flat[s:s + step]
            d = ((chunk[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)
            out[s:s + step] = d.argmin(axis=1)
        return out.reshape(_np.shape(arr)[:-1])

    def pixels_closest_colour(self, pixels, order: int = 2):
        """Map an (H, W, 3) array (or list of RGB tuples) to closest palette colours."""
        if _np is not None and not isinstance(pixels, list):
            arr = _np.asarray(pixels)
            idx = self._nearest_indices_np(arr)
            return _np.asarray(self.colours, dtype=_np.uint8)[idx]
        return [self.colours[self._nearest_index(*p[:3])] for p in pixels]

    def image_closest_colour(self, image, order: int = 2):
        """Quantise ``image`` to the nearest palette colours (no dithering)."""
        pixels, w, h = _image_rgb_pixels(image)
        if _np is not None:
            arr = _np.asarray(pixels, dtype=_np.float64).reshape(h, w, 3)
            return self._indices_to_image(self._nearest_indices_np(arr), w, h)
        return self._indices_to_image([self._nearest_index(*p) for p in pixels], w, h)

    # -- image construction ---------------------------------------------

    def _pil_palette(self) -> list[int]:
        flat = [v for c in self.colours for v in c]
        return flat + [0] * (768 - len(flat))

    def _indices_to_image(self, indices, w: int, h: int) -> Image.Image:
        img = Image.new("P", (w, h))
        img.putpalette(self._pil_palette())
        if _np is not None and hasattr(indices, "astype"):
            img.putdata(indices.astype(_np.uint8).reshape(-1).tolist())
        else:
            img.putdata(list(indices))
        return img

    def create_PIL_png_from_closest_colour(self, cc) -> Image.Image:
        """Build a P-mode image from an (H, W, 3) array of palette colours."""
        if _np is None:
            raise RuntimeError("numpy is required for create_PIL_png_from_closest_colour")
        arr = _np.asarray(cc)
        h, w = arr.shape[:2]
        return self._indices_to_image(self._nearest_indices_np(arr), w, h)

    def create_PIL_png_from_rgb_array(self, img_array) -> Image.Image:
        return self.image_closest_colour(img_array)


# ---------------------------------------------------------------------------
# Ordered dithering
# ---------------------------------------------------------------------------

def B(n: int) -> list[list[int]]:
    """Bayer index matrix of size ``n`` x ``n`` (n a power of two)."""
    if n < 2 or n & (n - 1):
        raise ValueError("Bayer matrix order must be a power of two >= 2")
    m = [[0, 2], [3, 1]]
    size = 2
    while size < n:
        nm = [[0] * (size * 2) for _ in range(size * 2)]
        for y in range(size):
            for x in range(size):
                v = 4 * m[y][x]
                nm[y][x] = v
                nm[y][x + size] = v + 2
                nm[y + size][x] = v + 3
                nm[y + size][x + size] = v + 1
        m, size = nm, size * 2
    return m


def _cluster_matrix(order: int) -> list[list[int]]:
    """Clustered-dot index matrix: low indices at the cell centre (spiral by distance)."""
    c = (order - 1) / 2.0
    cells = sorted(
        ((x - c) ** 2 + (y - c) ** 2, y, x) for y in range(order) for x in range(order)
    )
    m = [[0] * order for _ in range(order)]
    for rank, (_, y, x) in enumerate(cells):
        m[y][x] = rank
    return m


def _normalise(threshold_matrix: list[list[int]]) -> list[list[float]]:
    n = len(threshold_matrix) * len(threshold_matrix[0])
    return [[(v + 0.5) / n - 0.5 for v in row] for row in threshold_matrix]


def _thresholds_triplet(thresholds) -> tuple[float, float, float]:
    if isinstance(thresholds, (int, float)):
        return (float(thresholds),) * 3
    t = [float(v) for v in thresholds]
    if len(t) == 1:
        t *= 3
    return (t[0], t[1], t[2])


def _ordered(image, palette: Palette, thresholds, matrix: list[list[int]]) -> Image.Image:
    norm = _normalise(matrix)
    tr, tg, tb = _thresholds_triplet(thresholds)
    pixels, w, h = _image_rgb_pixels(image)
    my, mx = len(norm), len(norm[0])
    if _np is not None:
        arr = _np.asarray(pixels, dtype=_np.float64).reshape(h, w, 3)
        tile = _np.tile(_np.asarray(norm), (h // my + 1, w // mx + 1))[:h, :w]
        offs = tile[:, :, None] * _np.asarray([tr, tg, tb])[None, None, :]
        return palette._indices_to_image(palette._nearest_indices_np(arr + offs), w, h)
    out = []
    for y in range(h):
        row = norm[y % my]
        base = y * w
        for x in range(w):
            r, g, b = pixels[base + x]
            o = row[x % mx]
            out.append(palette._nearest_index(r + o * tr, g + o * tg, b + o * tb))
    return palette._indices_to_image(out, w, h)


def bayer_dithering(image, palette: Palette, thresholds, order: int = 8) -> Image.Image:
    """Ordered dithering with an ``order`` x ``order`` Bayer matrix."""
    trace_log("hitherdither", f"bayer_dithering order={order}")
    return _ordered(image, palette, thresholds, B(order))


def cluster_dot_dithering(image, palette: Palette, thresholds, order: int = 4) -> Image.Image:
    """Ordered dithering with a clustered-dot (half-tone) matrix."""
    trace_log("hitherdither", f"cluster_dot_dithering order={order}")
    return _ordered(image, palette, thresholds, _cluster_matrix(order))


def yliluomas_1_ordered_dithering(image, palette: Palette, order: int = 8) -> Image.Image:
    """Approximation of Yliluoma's algorithm 1 using Bayer ordered dithering."""
    trace_log("hitherdither", "yliluomas_1_ordered_dithering (approximated with Bayer)")
    return _ordered(image, palette, [64, 64, 64], B(order))


# ---------------------------------------------------------------------------
# Error diffusion
# ---------------------------------------------------------------------------

# Kernels: list of (dx, dy, weight), and divisor.
_DIFFUSION_KERNELS: dict[str, tuple[list[tuple[int, int, int]], int]] = {
    "floyd-steinberg": ([(1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)], 16),
    "atkinson": ([(1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1), (1, 1, 1), (0, 2, 1)], 8),
    "jarvis-judice-ninke": ([
        (1, 0, 7), (2, 0, 5),
        (-2, 1, 3), (-1, 1, 5), (0, 1, 7), (1, 1, 5), (2, 1, 3),
        (-2, 2, 1), (-1, 2, 3), (0, 2, 5), (1, 2, 3), (2, 2, 1)], 48),
    "stucki": ([
        (1, 0, 8), (2, 0, 4),
        (-2, 1, 2), (-1, 1, 4), (0, 1, 8), (1, 1, 4), (2, 1, 2),
        (-2, 2, 1), (-1, 2, 2), (0, 2, 4), (1, 2, 2), (2, 2, 1)], 42),
    "burkes": ([(1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4), (0, 1, 8), (1, 1, 4), (2, 1, 2)], 32),
    "sierra3": ([
        (1, 0, 5), (2, 0, 3),
        (-2, 1, 2), (-1, 1, 4), (0, 1, 5), (1, 1, 4), (2, 1, 2),
        (-1, 2, 2), (0, 2, 3), (1, 2, 2)], 32),
    "sierra2": ([(1, 0, 4), (2, 0, 3), (-2, 1, 1), (-1, 1, 2), (0, 1, 3), (1, 1, 2), (2, 1, 1)], 16),
    "sierra-2-4a": ([(1, 0, 2), (-1, 1, 1), (0, 1, 1)], 4),
}
_DIFFUSION_KERNELS["sierra-lite"] = _DIFFUSION_KERNELS["sierra-2-4a"]


def error_diffusion_dithering(image, palette: Palette, method: str = "floyd-steinberg",
                              order: int = 2) -> Image.Image:
    """Error-diffusion dithering (Floyd-Steinberg, Atkinson, Stucki, ...)."""
    if method not in _DIFFUSION_KERNELS:
        raise ValueError(f"unknown error diffusion method {method!r}; "
                         f"choose from {sorted(_DIFFUSION_KERNELS)}")
    trace_log("hitherdither", f"error_diffusion_dithering method={method}")
    kernel, div = _DIFFUSION_KERNELS[method]
    pixels, w, h = _image_rgb_pixels(image)
    buf = [[float(v) for v in p] for p in pixels]
    cols = palette.colours
    out = [0] * (w * h)
    for y in range(h):
        for x in range(w):
            i = y * w + x
            r, g, b = buf[i]
            idx = palette._nearest_index(r, g, b)
            out[i] = idx
            pr, pg, pb = cols[idx]
            er, eg, eb = r - pr, g - pg, b - pb
            for dx, dy, wt in kernel:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and ny < h:
                    p = buf[ny * w + nx]
                    f = wt / div
                    p[0] += er * f
                    p[1] += eg * f
                    p[2] += eb * f
    return palette._indices_to_image(out, w, h)


# ---------------------------------------------------------------------------
# Submodule layout matching upstream (hitherdither.ordered.bayer, ...)
# ---------------------------------------------------------------------------

def _module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    return mod


palette = _module("hitherdither.palette", Palette=Palette)
_bayer = _module("hitherdither.ordered.bayer", bayer_dithering=bayer_dithering, B=B, I=B)
_cluster = _module("hitherdither.ordered.cluster", cluster_dot_dithering=cluster_dot_dithering)
_yliluoma = _module("hitherdither.ordered.yliluoma",
                    yliluomas_1_ordered_dithering=yliluomas_1_ordered_dithering)
ordered = _module("hitherdither.ordered", bayer=_bayer, cluster=_cluster, yliluoma=_yliluoma)
diffusion = _module("hitherdither.diffusion",
                    error_diffusion_dithering=error_diffusion_dithering,
                    _DIFFUSION_MAPS=_DIFFUSION_KERNELS)

SUBMODULES = {
    "hitherdither.palette": palette,
    "hitherdither.ordered": ordered,
    "hitherdither.ordered.bayer": _bayer,
    "hitherdither.ordered.cluster": _cluster,
    "hitherdither.ordered.yliluoma": _yliluoma,
    "hitherdither.diffusion": diffusion,
}


def register(modules: dict | None = None) -> None:
    """Register ``hitherdither`` and its submodules in ``sys.modules``."""
    modules = sys.modules if modules is None else modules
    modules["hitherdither"] = sys.modules[__name__]
    modules.update(SUBMODULES)
