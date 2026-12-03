"""Badgeware mock for Pimoroni's badgeware firmware family (v3 API).

Tufty 2350, Badger 2350, and Blinky 2350 all ship with badgeware:
`screen` is a PicoVector `image` (pen/font as properties), `display` is
the underlying panel, `badge` is the input/system module. The API surface
is shared across devices; only the panel size and refresh behaviour differ
(read from `state["device"]` at install time).

Upstream reference:
  - vendor/picovector-micropython/api/*.py   (the PicoVector types)
  - vendor/<board>/modules/common/badgeware/  (badge, run, text, State ...)
  - https://badgewa.re/docs

Value types (vec2, rect, mat3, color, brush, tween, algorithm) live in
`badgeware_pv.py`. This module holds everything that touches pixels:
fonts, shapes, `image` and the display/badge plumbing.

Each image is a (H, W, 4) numpy array of straight-alpha RGBA in
PicoVector's memory order; brushes and filters are evaluated by
`badgeware_fx.py`. Only the screen is backed by a PicoGraphics instance,
used purely to push frames to the emulator display.

v2-era names (rom_font, pixel_font.load, SpriteSheet, AnimatedSprite,
scroll_text, load_font, mode, legacy argument orders) are kept so the
repo's own apps written against badgeware 2.x still run.
"""

import builtins
import math
import os
import struct as _struct
import time as _time
from typing import Optional

import numpy as np

from emulator import get_state
from emulator.mocks import badgeware as _legacy  # clamp/rnd/frnd/scroll_text
from emulator.mocks import badgeware_fx as fx
from emulator.mocks.badgeware_pv import (
    PATTERNS,
    _as_color,
    _Brush,
    _xy,
    _xywh,
    algorithm,
    brush,
    color,
    mat3,
    palette,
    rect,
    set_palette_variant,
    tween,
    vec2,
)
from emulator.mocks.base import trace_log
from emulator.mocks.fonts import _UNICODE_TO_ASCII
from emulator.mocks.picographics import DISPLAY_TUFTY_2350, PicoGraphics

clamp = _legacy.clamp
rnd = _legacy.rnd
frnd = _legacy.frnd

_PATTERNS = PATTERNS  # back-compat alias


# ── Display modes / buttons ──────────────────────────────────────────
LORES = 0b00
HIRES = 0b01
VSYNC = 0b10
FAST_UPDATE = 3 << 4
FULL_UPDATE = 0 << 4
MEDIUM_UPDATE = 2 << 4
DITHER = 1 << 8
NON_BLOCKING = 1 << 9
SS_X2 = 2 << 12  # Blinky supersampling factor lives in bits 12+
SS_X4 = 4 << 12

# Distinct sentinels (real hardware uses machine.Pin objects)
BUTTON_A = "BUTTON_A"
BUTTON_B = "BUTTON_B"
BUTTON_C = "BUTTON_C"
BUTTON_UP = "BUTTON_UP"
BUTTON_DOWN = "BUTTON_DOWN"
BUTTON_HOME = "BUTTON_HOME"

_PIN_TO_BUTTON = {
    # Tufty 2350 button pins
    7: BUTTON_A, 8: BUTTON_B, 9: BUTTON_C, 22: BUTTON_UP, 6: BUTTON_DOWN,
    # Badger 2350 button pins
    12: BUTTON_A, 13: BUTTON_B, 14: BUTTON_C, 15: BUTTON_UP, 11: BUTTON_DOWN,
}


def set_brightness(value):
    """Set display brightness (LED matrix / e-paper backlight)."""
    trace_log("badgeware", f"set_brightness({value})")


def mode(m, force=False):
    """v2-era alias for badge.mode()."""
    return badge.mode(m)


# ── Fonts ────────────────────────────────────────────────────────────
# Pimoroni `.ppf` pixel fonts and `.af` vector fonts are parsed directly so
# text renders at its true on-device size.

_PPF_CACHE: dict = {}
_AF_CACHE: dict = {}


class _PPFFont:
    """A parsed Pimoroni pixel font (.ppf).

    Binary layout (big-endian):
        'ppf!' | u16 flags | u32 glyph_count | u16 width | u16 height |
        char[32] name | glyph_count×(u32 codepoint, u16 width) |
        glyph_count × (1bpp bitmap, MSB-first, bytes_per_row from the
        font's max `width`, `height` rows).
    Advance is `(glyph.width + 1) * scale`; a space is `(width // 3) * scale`.
    """

    def __init__(self, width, height, index, widths, data, gds, bpr, name):
        self.width = width
        self.height = height
        self.name = name
        self._index = index
        self._widths = widths
        self._data = data
        self._gds = gds
        self._bpr = bpr

    @staticmethod
    def try_load(local_path):
        try:
            with open(local_path, "rb") as f:
                blob = f.read()
        except OSError:
            return None
        if len(blob) < 46 or blob[:4] != b"ppf!":
            return None
        (count,) = _struct.unpack_from(">I", blob, 6)
        (gw,) = _struct.unpack_from(">H", blob, 10)
        (gh,) = _struct.unpack_from(">H", blob, 12)
        name = blob[14:46].split(b"\0", 1)[0].decode("ascii", "replace")
        bpr = (gw + 7) >> 3
        gds = bpr * gh
        index = {}
        widths = [0] * count
        off = 46
        try:
            for i in range(count):
                cp, = _struct.unpack_from(">I", blob, off)
                w, = _struct.unpack_from(">H", blob, off + 4)
                index[cp] = i
                widths[i] = w
                off += 6
        except _struct.error:
            return None
        data = blob[off:off + gds * count]
        if len(data) < gds * count:
            return None
        return _PPFFont(gw, gh, index, widths, data, gds, bpr, name)

    def _slot(self, cp):
        gi = self._index.get(cp)
        if gi is None:
            sub = _UNICODE_TO_ASCII.get(cp)
            if sub:
                gi = self._index.get(ord(sub))
        return gi

    def measure(self, text, scale=1):
        """(w, h) of `text`; '\\n' starts a new line."""
        scale = max(1, int(scale))
        space = (self.width // 3) * scale
        w = max_w = 0
        lines = 1
        for ch in text:
            cp = ord(ch)
            if ch == "\n":
                max_w = max(max_w, w)
                w = 0
                lines += 1
            elif ch == "\r":
                continue
            elif cp == 32:
                w += space
            else:
                gi = self._slot(cp)
                if gi is not None:
                    w += (self._widths[gi] + 1) * scale
        return (max(max_w, w), self.height * scale * lines)

    def render(self, plot, x, y, text, scale=1):
        """Stamp a single line of glyphs via `plot(px, py, w, h)`; returns
        the advance in pixels."""
        scale = max(1, int(scale))
        bpr, h, gds, data = self._bpr, self.height, self._gds, self._data
        space = (self.width // 3) * scale
        cx = x
        for ch in text:
            cp = ord(ch)
            if cp == 32:
                cx += space
                continue
            gi = self._slot(cp)
            if gi is None:
                continue
            gw = self._widths[gi]
            base = gds * gi
            for row in range(h):
                ro = base + row * bpr
                py = y + row * scale
                bit = 0
                while bit < gw:
                    if data[ro + (bit >> 3)] & (0x80 >> (bit & 7)):
                        run = bit
                        while run + 1 < gw and data[ro + ((run + 1) >> 3)] & (0x80 >> ((run + 1) & 7)):
                            run += 1
                        plot(cx + bit * scale, py, (run - bit + 1) * scale, scale)
                        bit = run + 1
                    else:
                        bit += 1
            cx += (gw + 1) * scale
        return cx - x


class _AFFont:
    """A parsed PicoVector vector font (.af).

    Binary layout (big-endian):
        'af!?' | u16 flags | u16 glyph_count | u16 path_count |
        u16 point_count |
        glyph_count × (u16 codepoint, s8 x, s8 y, u8 w, u8 h, u8 advance,
                        u8 path_count) |
        (per glyph, per path) point_count: u16 if flags&1 else u8 |
        (per glyph, per path, per point) (s8 x, s8 y)
    """

    def __init__(self, glyphs):
        self._glyphs = glyphs  # codepoint -> (advance, [[(x, y), ...], ...])

    def _glyph(self, cp):
        g = self._glyphs.get(cp)
        if g is None:
            sub = _UNICODE_TO_ASCII.get(cp)
            if sub:
                g = self._glyphs.get(ord(sub))
        return g

    @staticmethod
    def try_load(local_path):
        try:
            with open(local_path, "rb") as f:
                blob = f.read()
        except OSError:
            return None
        if len(blob) < 12 or blob[:4] != b"af!?":
            return None
        try:
            flags, glyph_count, _pc, _ptc = _struct.unpack_from(">HHHH", blob, 4)
            off = 12
            recs = []
            for _ in range(glyph_count):
                cp, _x, _y, _w, _h, advance, path_count = _struct.unpack_from(">HbbBBBB", blob, off)
                off += 8
                recs.append([cp, advance, path_count, []])
            for rec in recs:
                for _ in range(rec[2]):
                    if flags & 1:
                        (n,) = _struct.unpack_from(">H", blob, off)
                        off += 2
                    else:
                        (n,) = _struct.unpack_from(">B", blob, off)
                        off += 1
                    rec[3].append(n)
            glyphs = {}
            for cp, advance, _path_count, path_lens in recs:
                paths = []
                for n in path_lens:
                    pts = []
                    for _ in range(n):
                        px, py = _struct.unpack_from(">bb", blob, off)
                        off += 2
                        pts.append((px, py))
                    paths.append(pts)
                glyphs[cp] = (advance, paths)
        except _struct.error:
            return None
        return _AFFont(glyphs)

    def measure(self, text, size):
        s = size / 128.0
        w = max_w = 0.0
        lines = 1
        for ch in text:
            if ch == "\n":
                max_w = max(max_w, w)
                w = 0.0
                lines += 1
                continue
            g = self._glyph(ord(ch))
            w += g[0] * s if g else 32 * s
        return (max(max_w, w), size * lines)

    def draw(self, fill_polygons, x, y, text, size, xf=None):
        """Render one line via `fill_polygons(subpaths)` (all of a glyph's
        contours at once so counters/holes render correctly)."""
        s = size / 128.0
        cx, cy = x, y + size
        for ch in text:
            g = self._glyph(ord(ch))
            if g:
                advance, paths = g
                subpaths = [
                    [(cx + s * px, cy + s * py) for px, py in pts]
                    for pts in paths if len(pts) >= 3
                ]
                if xf is not None:
                    subpaths = [[xf.apply(px, py) for px, py in sp] for sp in subpaths]
                if subpaths:
                    fill_polygons(subpaths)
                cx += advance * s
            else:
                cx += 32 * s
        return cx - x


def _resolve(path):
    from emulator.mocks import _translate_path
    return _translate_path(path)


class pixel_font:
    """A bitmap font loaded from a .ppf file (via `font.<name>` /
    `font.load(...)`). Renders at integer scales only."""

    def __init__(self, name="sins", path=None):
        self._name = name
        self._path = path
        self._resolved = False
        self._ppf = None

    @staticmethod
    def load(path):
        """v2-era loader (`pixel_font.load(path)`)."""
        name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return pixel_font(name, path=path)

    def _ppf_font(self):
        if self._resolved:
            return self._ppf
        self._resolved = True
        local = _resolve(self._path if self._path else f"/rom/fonts/{self._name}.ppf")
        if local not in _PPF_CACHE:
            _PPF_CACHE[local] = _PPFFont.try_load(local)
        self._ppf = _PPF_CACHE[local]
        return self._ppf

    @property
    def height(self):
        ppf = self._ppf_font()
        return ppf.height if ppf else 8

    @property
    def name(self):
        ppf = self._ppf_font()
        return ppf.name if ppf and ppf.name else self._name

    def __repr__(self):
        return f'pixel_font("{self._path or "/rom/fonts/" + self._name + ".ppf"}")'


class vector_font:
    """A scalable vector font (.af), drawn at a point size."""

    def __init__(self, path):
        self._path = path
        self._resolved = False
        self._af = None

    def _af_font(self):
        if self._resolved:
            return self._af
        self._resolved = True
        local = _resolve(self._path)
        if local not in _AF_CACHE:
            _AF_CACHE[local] = _AFFont.try_load(local)
        self._af = _AF_CACHE[local]
        return self._af

    @property
    def height(self):
        return 12

    def __repr__(self):
        return f'vector_font("{self._path}")'


# v2-era internal names
_PixelFont = pixel_font
_VectorFont = vector_font

_FONT_SEARCH_PATHS = ("/rom/fonts", "/system/assets/fonts", "/fonts", "/assets", "")


def _sniff_font(path):
    local = _resolve(path)
    try:
        with open(local, "rb") as f:
            magic = f.read(4)
    except OSError:
        raise OSError(f'Font "{path}" not found!') from None
    if magic == b"af!?":
        return vector_font(path)
    if magic == b"ppf!":
        name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return pixel_font(name, path=path)
    raise OSError(f"'{path}' is not a font (bad magic marker)")


class _FontNamespace:
    """`font` — `font.<name>` returns the ROM pixel font
    /rom/fonts/<name>.ppf (AttributeError if absent), `font.load(name_or_path)`
    sniffs .af/.ppf, and `dir(font)` lists the ROM fonts."""

    def __init__(self):
        self._cache = {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        cache = self.__dict__["_cache"]
        if name in cache:
            return cache[name]
        if not os.path.isfile(_resolve(f"/rom/fonts/{name}.ppf")):
            raise AttributeError(f"font has no attribute '{name}'")
        f = pixel_font(name)
        cache[name] = f
        return f

    @staticmethod
    def load(name):
        if "/" in name:
            return _sniff_font(name)
        has_ext = name.endswith(".af") or name.endswith(".ppf")
        for base in _FONT_SEARCH_PATHS:
            for ext in ("",) if has_ext else (".af", ".ppf"):
                p = f"{base}/{name}{ext}"
                if os.path.isfile(_resolve(p)):
                    return _sniff_font(p)
        raise OSError(f'Font "{name}" not found!')

    def __dir__(self):
        try:
            return sorted(f[:-4] for f in os.listdir(_resolve("/rom/fonts")) if f.endswith(".ppf"))
        except OSError:
            return []


font = _FontNamespace()
rom_font = font  # v2-era name


def load_font(path):
    """v2-era `load_font(path)` builtin."""
    return font.load(path)


# ── Shapes ───────────────────────────────────────────────────────────
ALIGN_OUTER, ALIGN_INNER, ALIGN_CENTER = 0, 1, 2
PATH_CLOSED, PATH_OPEN = 0, 1 << 2
JOIN_MITER, JOIN_ROUND, JOIN_BEVEL = 0, 1 << 3, 2 << 3
CAP_BUTT, CAP_ROUND, CAP_SQUARE = 0, 1 << 5, 2 << 5


def _curve_steps(r, degrees=360.0):
    return max(8, min(256, int(math.ceil(abs(r) * abs(degrees) / 360.0 * 1.5)) + 8))


def _signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2


def _offset_ring(pts, d, miter_limit=4.0):
    """Offset a closed ring by d along its outward normal (miter joins)."""
    n = len(pts)
    if n < 2:
        return list(pts)
    sign = 1 if _signed_area(pts) > 0 else -1  # y-down: positive = clockwise
    out = []
    for i in range(n):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        nx_, ny_ = pts[(i + 1) % n]
        e1x, e1y = cx - px, cy - py
        e2x, e2y = nx_ - cx, ny_ - cy
        l1 = math.hypot(e1x, e1y) or 1.0
        l2 = math.hypot(e2x, e2y) or 1.0
        # outward normal of each edge
        n1x, n1y = sign * e1y / l1, -sign * e1x / l1
        n2x, n2y = sign * e2y / l2, -sign * e2x / l2
        mx, my = n1x + n2x, n1y + n2y
        ml = math.hypot(mx, my)
        if ml < 1e-6:
            mx, my, k = n1x, n1y, 1.0
        else:
            mx, my = mx / ml, my / ml
            cos_half = mx * n1x + my * n1y
            k = 1.0 / cos_half if cos_half > 1e-3 else miter_limit
            k = min(k, miter_limit)
        out.append((cx + mx * d * k, cy + my * d * k))
    return out


def _segment_quad(x1, y1, x2, y2, w, ext1=0.0, ext2=0.0):
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy)
    if ln == 0:
        return None
    ux, uy = dx / ln, dy / ln
    x1, y1 = x1 - ux * ext1, y1 - uy * ext1
    x2, y2 = x2 + ux * ext2, y2 + uy * ext2
    nx_, ny_ = -uy * w / 2, ux * w / 2
    quad = [(x1 + nx_, y1 + ny_), (x2 + nx_, y2 + ny_), (x2 - nx_, y2 - ny_), (x1 - nx_, y1 - ny_)]
    if _signed_area(quad) < 0:
        quad.reverse()
    return quad


def _circle_pts(cx, cy, r, steps=None):
    steps = steps or _curve_steps(r)
    return [(cx + r * math.cos(2 * math.pi * i / steps), cy + r * math.sin(2 * math.pi * i / steps))
            for i in range(steps)]


class _Shape:
    """A vector shape: a list of contours (lists of (x, y)) plus an optional
    `transform` (mat3). `stroke()` replaces it with its stroked outline."""

    def __init__(self, contours, kind="custom"):
        self.kind = kind
        self._contours = [list(c) for c in contours if len(c) >= 2]
        self._transform = None
        self._nonzero = False  # stroke outlines are unioned with non-zero

    @property
    def transform(self):
        return self._transform

    @transform.setter
    def transform(self, value):
        self._transform = value

    def stroke(self, width, flags=0, miter_limit=4.0):
        w = float(width)
        align = flags & 3
        open_path = bool(flags & PATH_OPEN)
        cap = flags & (3 << 5)
        out = []
        if open_path:
            for c in self._contours:
                ext = w / 2 if cap in (CAP_SQUARE, CAP_ROUND) else 0.0
                for i in range(len(c) - 1):
                    q = _segment_quad(*c[i], *c[i + 1], w,
                                      ext if i == 0 else w / 2,
                                      ext if i == len(c) - 2 else 0.0)
                    if q:
                        out.append(q)
                if cap == CAP_ROUND:
                    for p in (c[0], c[-1]):
                        out.append(_circle_pts(p[0], p[1], w / 2))
            self._nonzero = True
        else:
            lo, hi = {ALIGN_OUTER: (0.0, w), ALIGN_INNER: (-w, 0.0)}.get(align, (-w / 2, w / 2))
            for c in self._contours:
                if len(c) < 3:
                    continue
                outer = _offset_ring(c, hi, miter_limit)
                inner = _offset_ring(c, lo, miter_limit)
                out.append(outer)
                out.append(list(reversed(inner)))
            self._nonzero = False
        self._contours = out
        return self

    def bounds(self):
        pts = [p for c in self.contours() for p in c]
        if not pts:
            return rect(0, 0, 0, 0)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def contours(self):
        """Contours after applying the transform."""
        if self._transform is None:
            return self._contours
        ap = self._transform.apply
        return [[ap(x, y) for x, y in c] for c in self._contours]


def _contour(points):
    """A PathList contour: list of vec2/(x, y), or a flat array of floats."""
    pts = list(points)
    if pts and isinstance(pts[0], (int, float)):
        return [(float(pts[i]), float(pts[i + 1])) for i in range(0, len(pts) - 1, 2)]
    return [(float(p.x), float(p.y)) if hasattr(p, "x") else (float(p[0]), float(p[1])) for p in pts]


def _is_point(p):
    return hasattr(p, "x") or (isinstance(p, (tuple, list)) and len(p) == 2
                               and all(isinstance(v, (int, float)) for v in p))


class _ShapeFactory:
    """`shape` — factory for vector shapes (all angles in degrees, 0° at
    12 o'clock, clockwise)."""

    ALIGN_OUTER, ALIGN_INNER, ALIGN_CENTER = ALIGN_OUTER, ALIGN_INNER, ALIGN_CENTER
    PATH_CLOSED, PATH_OPEN = PATH_CLOSED, PATH_OPEN
    JOIN_MITER, JOIN_ROUND, JOIN_BEVEL = JOIN_MITER, JOIN_ROUND, JOIN_BEVEL
    CAP_BUTT, CAP_ROUND, CAP_SQUARE = CAP_BUTT, CAP_ROUND, CAP_SQUARE

    @staticmethod
    def custom(*paths):
        if len(paths) == 1 and paths[0] and not _is_point(paths[0][0]) \
                and not isinstance(paths[0][0], (int, float)):
            paths = paths[0]  # custom([contour, contour, ...])
        elif len(paths) == 1:
            paths = [paths[0]]  # custom(contour)
        return _Shape([_contour(p) for p in paths])

    @staticmethod
    def combine(*shapes):
        if len(shapes) == 1 and isinstance(shapes[0], (list, tuple)):
            shapes = shapes[0]
        contours = []
        nonzero = False
        for s in shapes:
            for sub in (s if isinstance(s, (list, tuple)) else [s]):
                contours.extend(sub.contours())
                nonzero = nonzero or sub._nonzero
        out = _Shape(contours, "combined")
        out._nonzero = nonzero
        return out

    @staticmethod
    def regular_polygon(*args):
        cx, cy, i = _xy(args)
        r, sides = float(args[i]), int(args[i + 1])
        sides = max(3, sides)
        return _Shape([[(cx + r * math.sin(2 * math.pi * k / sides), cy - r * math.cos(2 * math.pi * k / sides))
                        for k in range(sides)]], "regular_polygon")

    @staticmethod
    def circle(*args):
        cx, cy, i = _xy(args)
        return _Shape([_circle_pts(cx, cy, float(args[i]))], "circle")

    @staticmethod
    def ellipse(*args):
        cx, cy, i = _xy(args)
        rx, ry = float(args[i]), float(args[i + 1])
        steps = _curve_steps(max(rx, ry))
        return _Shape([[(cx + rx * math.cos(2 * math.pi * k / steps), cy + ry * math.sin(2 * math.pi * k / steps))
                        for k in range(steps)]], "ellipse")

    @staticmethod
    def rectangle(*args):
        x, y, w, h, i = _xywh(args)
        if len(args) > i:  # v2-era rectangle(x, y, w, h, radius)
            return _ShapeFactory.rounded_rectangle(x, y, w, h, args[i])
        return _Shape([[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]], "rectangle")

    @staticmethod
    def rounded_rectangle(*args):
        x, y, w, h, i = _xywh(args)
        radii = [float(a) for a in args[i:i + 4]] or [0.0]
        r1 = radii[0]
        r2, r3, r4 = (radii[1:] + [r1, r1, r1])[:3]
        max_r = min(abs(w), abs(h)) / 2
        pts = []
        for cx, cy, rad, start in (
            (x + r1, y + r1, r1, 180), (x + w - r2, y + r2, r2, 270),
            (x + w - r3, y + h - r3, r3, 0), (x + r4, y + h - r4, r4, 90),
        ):
            rad = min(rad, max_r)
            if rad <= 0:
                corner = {180: (x, y), 270: (x + w, y), 0: (x + w, y + h), 90: (x, y + h)}[start]
                pts.append(corner)
                continue
            steps = max(2, int(rad / 5) + 1)
            for k in range(steps + 1):
                a = math.radians(start + 90 * k / steps)
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        return _Shape([pts], "rounded_rectangle")

    @staticmethod
    def squircle(*args):
        cx, cy, i = _xy(args)
        s = float(args[i])
        n = max(2.0, float(args[i + 1])) if len(args) > i + 1 else 4.0
        steps = _curve_steps(s)
        pts = []
        for k in range(steps):
            t = 2 * math.pi * (steps - k) / steps
            ct, st = math.cos(t), math.sin(t)
            pts.append((cx + math.copysign(abs(ct) ** (2 / n), ct) * s,
                        cy + math.copysign(abs(st) ** (2 / n), st) * s))
        return _Shape([pts], "squircle")

    @staticmethod
    def _sweep(cx, cy, r, from_a, to_a):
        steps = _curve_steps(r, to_a - from_a)
        a0, a1 = math.radians(from_a - 90), math.radians(to_a - 90)
        return [(cx + r * math.cos(a0 + (a1 - a0) * k / steps), cy + r * math.sin(a0 + (a1 - a0) * k / steps))
                for k in range(steps + 1)]

    @staticmethod
    def arc(*args):
        cx, cy, i = _xy(args)
        inner, outer, from_a, to_a = (float(a) for a in args[i:i + 4])
        pts = _ShapeFactory._sweep(cx, cy, outer, from_a, to_a)
        pts += list(reversed(_ShapeFactory._sweep(cx, cy, inner, from_a, to_a)))
        return _Shape([pts], "arc")

    @staticmethod
    def pie(*args):
        cx, cy, i = _xy(args)
        r, from_a, to_a = (float(a) for a in args[i:i + 3])
        return _Shape([_ShapeFactory._sweep(cx, cy, r, from_a, to_a) + [(cx, cy)]], "pie")

    @staticmethod
    def star(*args):
        cx, cy, i = _xy(args)
        points, outer, inner = int(args[i]), float(args[i + 1]), float(args[i + 2])
        points = max(2, points)
        pts = []
        for k in range(points * 2):
            step = math.pi * 2 / (points * 2) * k
            r = outer if k % 2 == 0 else inner
            pts.append((cx + math.sin(step) * r, cy + math.cos(step) * r))
        return _Shape([pts], "star")

    @staticmethod
    def line(*args):
        x1, y1, i = _xy(args)
        x2, y2, i = _xy(args, i)
        w = float(args[i]) if len(args) > i else 1.0
        q = _segment_quad(x1, y1, x2, y2, w)
        return _Shape([q] if q else [], "line")


shape = _ShapeFactory()


# ── spritesheet ──────────────────────────────────────────────────────
class spritesheet:
    """A cols x rows grid over an image; cells are views sharing pixels."""

    ROWS, COLUMNS = 0, 1

    def __init__(self, source, cols=0, rows=0):
        self._source = source
        self._cols = max(1, int(cols or 1))
        self._rows = max(1, int(rows or 1))
        self.direction = spritesheet.ROWS
        self._cache = {}

    @staticmethod
    def load(path_or_bytes, cols=0, rows=0):
        return spritesheet(image.load(path_or_bytes), cols, rows)

    cols = property(lambda self: self._cols)
    rows = property(lambda self: self._rows)
    sprites = property(lambda self: self._cols * self._rows)
    timings = property(lambda self: None)
    source = property(lambda self: self._source)

    def sprite(self, x, y=None):
        if y is None:
            n = int(x)
            total = self.sprites
            n = n + total if n < 0 else n
            n = max(0, min(total - 1, n))
            if self.direction == spritesheet.COLUMNS:
                x, y = n // self._rows, n % self._rows
            else:
                x, y = n % self._cols, n // self._cols
        x = max(0, min(self._cols - 1, int(x)))
        y = max(0, min(self._rows - 1, int(y)))
        key = (x, y)
        cell = self._cache.get(key)
        if cell is None:
            tw = self._source.width // self._cols
            th = self._source.height // self._rows
            cell = self._source.window(x * tw, y * th, tw, th)
            self._cache[key] = cell
        return cell

    def __repr__(self):
        return f"spritesheet({self._cols} x {self._rows}, {self.sprites} cells)"


class AnimatedSprite:
    """v2-era animation helper over a SpriteSheet."""

    def __init__(self, sheet, x, y, count, horizontal=True):
        self._sheet = sheet
        self._x, self._y = x, y
        self._horizontal = horizontal
        if count is None:
            count = (sheet.columns - x) if horizontal else (sheet.rows - y)
        self.count = count

    def frame(self, frame_index=0):
        if self.count <= 0:
            return self._sheet.sprite(self._x, self._y)
        i = frame_index % self.count
        if self._horizontal:
            return self._sheet.sprite(self._x + i, self._y)
        return self._sheet.sprite(self._x, self._y + i)


class SpriteSheet:
    """v2-era `SpriteSheet(path, columns, rows)`."""

    def __init__(self, source_path, columns, rows):
        self._sheet = spritesheet.load(source_path, columns, rows)
        self.columns = self._sheet.cols
        self.rows = self._sheet.rows

    def sprite(self, x, y):
        return self._sheet.sprite(x, y)

    def animation(self, x=0, y=0, count=None, horizontal=True):
        return AnimatedSprite(self, x, y, count, horizontal)


# ── text markup registry (text.GLYPH_RENDERERS) ──────────────────────
_GLYPHS: dict = {}


# ── image ────────────────────────────────────────────────────────────
def _drawop(method):
    """Mark a public drawing call: brush results are computed once per
    outermost call (over its bounding box) and spans copy from them."""
    def wrapper(self, *args, **kw):
        outer = self._depth == 0
        self._depth += 1
        if outer:
            self._layer = None
            self._box = None
        try:
            return method(self, *args, **kw)
        finally:
            self._depth -= 1
            if outer:
                self._layer = None
                self._box = None
    wrapper.__name__ = method.__name__
    wrapper.__doc__ = method.__doc__
    return wrapper


class image:
    """An RGBA pixel buffer (the screen, off-screen canvases, sub-views).

    Backed by a ``(H, W, 4)`` uint8 numpy array of straight-alpha RGBA, in
    PicoVector's memory order. `window()` / sprite cells are numpy views
    sharing the parent's pixels. On Python 3.12+ the image also exports the
    buffer protocol, so `memoryview(img)` (and viper `ptr32` code) works.
    """

    OFF, X2, X4 = 0, 1, 2
    EVEN_ODD, NON_ZERO = 0, 1
    NEAREST, BILINEAR, BICUBIC = 0, 1, 2
    QR_LOW, QR_MEDIUM, QR_QUARTILE, QR_HIGH = 0, 1, 2, 3
    LEFT, CENTER, RIGHT = 0, 1, 2
    TOP, MIDDLE, BOTTOM = 0, 1, 2
    CLIP, ELLIPSES = 0, 1

    _TRANSPARENT = -1

    def __init__(self, width, height, buffer=None, *, _view=None):
        w, h = int(width), int(height)
        if _view is not None:
            self._arr = _view
        elif buffer is not None:
            arr = np.frombuffer(buffer, dtype=np.uint8, count=w * h * 4).reshape(h, w, 4)
            self._arr = arr if arr.flags.writeable else arr.copy()
        else:
            self._arr = np.zeros((h, w, 4), dtype=np.uint8)
        self._clip = (0, 0, w, h)
        self._depth = 0
        self._layer = None
        self._box = None
        self._pen = color.white
        self._solid = None
        self._font = None
        self.antialias = image.OFF
        self.fill_rule = image.EVEN_ODD
        self._alpha = 255
        self._cursor = None  # (x, y, origin_x)
        self._palette = None
        self.pen = color.white
        self._font = pixel_font("sins")

    def __repr__(self):
        return f"image({self.width} x {self.height})"

    # ── buffer protocol (Python 3.12+) ───────────────────────────────
    def __buffer__(self, flags):
        if not self._arr.flags.c_contiguous:
            raise BufferError("image view is not contiguous")
        return memoryview(self._arr)

    def __release_buffer__(self, view):
        view.release()

    # ── geometry ─────────────────────────────────────────────────────
    width = property(lambda self: self._arr.shape[1])
    height = property(lambda self: self._arr.shape[0])
    stride = property(lambda self: self._arr.strides[0])
    has_palette = property(lambda self: self._palette is not None)
    palette_size = property(lambda self: len(self._palette) if self._palette else 0)

    @property
    def palette(self):
        return self._palette

    @palette.setter
    def palette(self, value):
        self._palette = value if value is None or isinstance(value, palette) else palette(value)

    @property
    def raw(self):
        if self._arr.flags.c_contiguous:
            return memoryview(self._arr).cast("B")
        return bytearray(self._arr.tobytes())

    def _resize(self, w, h):
        """Reallocate as opaque black (screen only — mode changes)."""
        self._arr = np.zeros((int(h), int(w), 4), dtype=np.uint8)
        self._arr[..., 3] = 255
        self._clip = (0, 0, int(w), int(h))

    @property
    def clip(self):
        x0, y0, x1, y1 = self._clip
        return rect(x0, y0, x1 - x0, y1 - y0)

    @clip.setter
    def clip(self, r):
        if r is None:
            self._clip = (0, 0, self.width, self.height)
            return
        x, y, w, h, _ = _xywh((r,))
        x0 = max(0, int(math.floor(x)))
        y0 = max(0, int(math.floor(y)))
        x1 = min(self.width, int(math.ceil(x + w)))
        y1 = min(self.height, int(math.ceil(y + h)))
        self._clip = (x0, y0, max(x0, x1), max(y0, y1))

    @property
    def alpha(self):
        return self._alpha

    @alpha.setter
    def alpha(self, v):
        self._alpha = max(0, min(255, int(v)))
        self._sync_pen()

    @property
    def cursor(self):
        c = self._cursor
        return vec2(c[0], c[1]) if c else vec2(0, 0)

    @cursor.setter
    def cursor(self, v):
        x, y, _ = _xy((v,))
        self._cursor = (x, y, x)

    # ── pen / font ───────────────────────────────────────────────────
    @property
    def pen(self):
        return self._pen

    @pen.setter
    def pen(self, value):
        self._pen = value
        self._sync_pen()

    def _sync_pen(self):
        p = self._pen
        self._layer = None
        if isinstance(p, tuple):  # v2-era legacy brush tuple
            p = _as_color(p[1] if len(p) > 1 and isinstance(p[1], int) else color.white)
        if isinstance(p, int) and not isinstance(p, _Brush):
            r, g, b, a = fx.rgba_of(p)
            self._solid = np.array((r, g, b, 255), np.uint8) if a == 255 and self._alpha == 255 else None
        else:
            self._solid = None

    @property
    def font(self):
        return self._font

    @font.setter
    def font(self, value):
        self._font = value

    # ── brush evaluation ─────────────────────────────────────────────
    def _hint(self, x0, y0, x1, y1):
        """Bounding box of the current drawing call (outermost only)."""
        if self._box is None and self._depth <= 1:
            cx0, cy0, cx1, cy1 = self._clip
            self._box = (max(cx0, int(math.floor(x0))), max(cy0, int(math.floor(y0))),
                         min(cx1, int(math.ceil(x1)) + 1), min(cy1, int(math.ceil(y1)) + 1))

    def _get_layer(self, y, x0, x1):
        lay = self._layer
        if lay is not None:
            lx, ly, w, h, _ = lay
            if ly <= y < ly + h and lx <= x0 and x1 <= lx + w:
                return lay
        bx0, by0, bx1, by1 = self._box if self._box is not None else self._clip
        if not (by0 <= y < by1 and bx0 <= x0 and x1 <= bx1):
            bx0, by0, bx1, by1 = self._clip
        w, h = max(0, bx1 - bx0), max(0, by1 - by0)
        p = self._pen
        dst = self._arr[by0:by0 + h, bx0:bx0 + w]
        if isinstance(p, _Brush):
            res = fx.render_brush(p, self._arr, bx0, by0, w, h)
        else:
            c = p if isinstance(p, int) else color.white
            layer = np.empty_like(dst)
            layer[:] = fx.rgba_of(c)
            res = fx.over(dst, layer)
        if self._alpha < 255:
            res = fx.lerp(dst, res, self._alpha / 255)
        self._layer = (bx0, by0, w, h, res)
        return self._layer

    # ── low-level span writer (local coords, x1 exclusive) ───────────
    def _span(self, y, x0, x1):
        cx0, cy0, cx1, cy1 = self._clip
        if y < cy0 or y >= cy1:
            return
        if x0 < cx0:
            x0 = cx0
        if x1 > cx1:
            x1 = cx1
        if x0 >= x1:
            return
        if self._solid is not None:
            self._arr[y, x0:x1] = self._solid
            return
        lx, ly, _w, _h, res = self._get_layer(y, x0, x1)
        self._arr[y, x0:x1] = res[y - ly, x0 - lx:x1 - lx]

    def _rect_px(self, x, y, w, h):
        cx0, cy0, cx1, cy1 = self._clip
        x0, y0 = max(cx0, x), max(cy0, y)
        x1, y1 = min(cx1, x + w), min(cy1, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        if self._solid is not None:
            self._arr[y0:y1, x0:x1] = self._solid
            return
        for yy in range(y0, y1):
            self._span(yy, x0, x1)

    def _fill_polygons(self, subpaths, nonzero=None):
        """Scanline fill (pixel-centre sampling) across all contours."""
        if nonzero is None:
            nonzero = self.fill_rule == image.NON_ZERO
        edges = []
        xmin = ymin = math.inf
        xmax = ymax = -math.inf
        for pts in subpaths:
            n = len(pts)
            if n < 3:
                continue
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                xmin, xmax = min(xmin, x1), max(xmax, x1)
                if y1 == y2:
                    continue
                d = 1
                if y1 > y2:
                    x1, y1, x2, y2, d = x2, y2, x1, y1, -1
                edges.append((y1, y2, x1, (x2 - x1) / (y2 - y1), d))
                ymin = min(ymin, y1)
                ymax = max(ymax, y2)
        if not edges:
            return
        self._hint(xmin, ymin, xmax, ymax)
        cy0, cy1 = self._clip[1], self._clip[3]
        ys = max(cy0, int(math.floor(ymin)))
        ye = min(cy1 - 1, int(math.ceil(ymax)))
        for y in range(ys, ye + 1):
            sy = y + 0.5
            xs = [(x0 + (sy - y0) * dx, d) for y0, y1, x0, dx, d in edges if y0 <= sy < y1]
            if not xs:
                continue
            xs.sort()
            if nonzero:
                wind = 0
                start = None
                for x, d in xs:
                    prev = wind
                    wind += d
                    if prev == 0 and wind != 0:
                        start = x
                    elif prev != 0 and wind == 0 and start is not None:
                        self._span(y, int(math.ceil(start - 0.5)), int(math.ceil(x - 0.5)))
            else:
                for i in range(0, len(xs) - 1, 2):
                    self._span(y, int(math.ceil(xs[i][0] - 0.5)), int(math.ceil(xs[i + 1][0] - 0.5)))

    def _fill_polygon(self, pts):
        self._fill_polygons([pts])

    def _pixel(self, x, y):
        xi, yi = int(math.floor(x)), int(math.floor(y))
        self._span(yi, xi, xi + 1)

    def _get24(self, x, y):
        """rgb24 at local (x, y); -1 if fully transparent or outside."""
        if 0 <= x < self.width and 0 <= y < self.height:
            r, g, b, a = (int(v) for v in self._arr[y, x])
            return -1 if a == 0 else (r << 16) | (g << 8) | b
        return -1

    # ── drawing ──────────────────────────────────────────────────────
    @_drawop
    def clear(self):
        x0, y0, x1, y1 = self._clip
        self._hint(x0, y0, x1 - 1, y1 - 1)
        self._rect_px(x0, y0, x1 - x0, y1 - y0)

    @_drawop
    def rectangle(self, *args):
        x, y, w, h, _ = _xywh(args)
        x0, y0 = int(math.floor(x)), int(math.floor(y))
        x1, y1 = int(math.floor(x + w)), int(math.floor(y + h))
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        self._hint(x0, y0, x1, y1)
        self._rect_px(x0, y0, x1 - x0, y1 - y0)

    @_drawop
    def hspan(self, x, y, w):
        self._span(int(y), int(x), int(x) + int(w))

    @_drawop
    def vspan(self, x, y, h):
        self._hint(x, y, x + 1, y + h)
        self._rect_px(int(x), int(y), 1, int(h))

    @_drawop
    def put(self, *args):
        x, y, _ = _xy(args)
        self._hint(x, y, x + 1, y + 1)
        self._pixel(x, y)

    pixel = put

    def get(self, *args):
        x, y, _ = _xy(args)
        xi, yi = int(x), int(y)
        if 0 <= xi < self.width and 0 <= yi < self.height:
            return color.rgb(*(int(v) for v in self._arr[yi, xi]))
        return color.rgb(0, 0, 0, 0)

    @_drawop
    def circle(self, *args):
        cx, cy, i = _xy(args)
        self._fill_polygon(_circle_pts(cx, cy, float(args[i])))

    @_drawop
    def triangle(self, *args):
        ax, ay, i = _xy(args)
        bx, by, i = _xy(args, i)
        cx, cy, _ = _xy(args, i)
        self._fill_polygon([(ax, ay), (bx, by), (cx, cy)])

    @_drawop
    def line(self, *args):
        x0, y0, i = _xy(args)
        x1, y1, _ = _xy(args, i)
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        self._hint(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self._span(y0, x0, x0 + 1)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    @_drawop
    def shape(self, s):
        if isinstance(s, (list, tuple)):
            contours = []
            for sub in s:
                contours.extend(sub.contours())
            nonzero = any(sub._nonzero for sub in s) or None
        else:
            contours = s.contours()
            nonzero = True if s._nonzero else None
        if contours:
            self._fill_polygons(contours, nonzero=nonzero)

    def shapes(self, entries):
        saved = self._pen
        for e in entries:
            if isinstance(e, tuple) and len(e) == 2 and isinstance(e[0], _Shape):
                self.pen = e[1]
                self.shape(e[0])
                self.pen = saved
            else:
                self.shape(e)

    def batch(self, commands):
        for cmd in commands:
            getattr(self, cmd[0])(*cmd[1:])

    # ── text ─────────────────────────────────────────────────────────
    def _font_is_vector(self):
        return isinstance(self._font, vector_font) and self._font._af_font() is not None

    def _measure_run(self, s, size):
        f = self._font
        if self._font_is_vector():
            return f._af_font().measure(s, size if size > 0 else 12.0)
        ppf = f._ppf_font() if isinstance(f, pixel_font) else None
        if ppf:
            return ppf.measure(s, int(size) if size > 0 else 1)
        return (len(s) * 6, 8)

    def _line_height(self, size):
        if self._font_is_vector():
            return size if size > 0 else 12.0
        f = self._font
        return (f.height if isinstance(f, pixel_font) else 8) * (int(size) if size > 0 else 1)

    def _draw_run(self, s, x, y, size, xf=None):
        """Draw a single line run at (x, y). Returns the advance."""
        f = self._font
        if self._font_is_vector():
            return f._af_font().draw(self._fill_polygons, x, y, s, size if size > 0 else 12.0, xf)
        ppf = f._ppf_font() if isinstance(f, pixel_font) else None
        scale = int(size) if size > 0 else 1
        if ppf is None:
            return len(s) * 6 * scale
        if xf is None:
            return ppf.render(lambda px, py, w, h: self._rect_px(int(px), int(py), w, h),
                              int(math.floor(x)), int(math.floor(y)), s, scale)

        def plot(px, py, w, h):
            corners = [xf.apply(px, py), xf.apply(px + w, py), xf.apply(px + w, py + h), xf.apply(px, py + h)]
            self._fill_polygon(corners)
        return ppf.render(plot, x, y, s, scale)

    def _draw_lines(self, s, size, xf):
        """Draw `s` from the caret, honouring '\\n'; caret ends one line down."""
        cx, cy, ox = self._cursor
        lh = self._line_height(size)
        for i, line in enumerate(s.split("\n")):
            if i:
                cx, cy = ox, cy + lh
            cx += self._markup_line(line, cx, cy, size, xf, draw=True)
        self._cursor = (ox, cy + lh, ox)

    def _tokens(self, line):
        """Split a line into ('word', s) / ('space', n) / ('glyph', fn, params)."""
        out = []
        i, n = 0, len(line)
        while i < n:
            ch = line[i]
            if ch == " ":
                j = i
                while j < n and line[j] == " ":
                    j += 1
                out.append(("space", j - i))
                i = j
                continue
            if ch == "\r":
                i += 1
                continue
            if ch == "[":
                if i + 1 < n and line[i + 1] == "[":
                    out.append(("word", "["))
                    i += 2
                    continue
                close = line.find("]", i + 1)
                if close != -1:
                    code = line[i + 1:close]
                    name, _, params = code.partition(":")
                    fn = _GLYPHS.get(name)
                    if fn is not None:
                        out.append(("glyph", fn, tuple(params.split(",")) if params else ()))
                        i = close + 1
                        continue
            j = i + 1
            while j < n and line[j] not in " [\r":
                j += 1
            out.append(("word", line[i:j]))
            i = j
        return out

    def _space_w(self, size, word_spacing=1.0):
        w = self._measure_run(" ", size)[0] or self._line_height(size) / 3
        return w * word_spacing

    def _item_w(self, tok, size):
        if tok[0] == "word":
            return self._measure_run(tok[1], size)[0]
        w = tok[1](self, tok[2], True)
        return float(w or 0)

    def _markup_line(self, line, x, y, size, xf, draw, word_spacing=1.0):
        """Draw/measure one physical line with inline markup; returns width."""
        if "[" not in line and draw:
            return self._draw_run(line, x, y, size, xf)
        if "[" not in line:
            return self._measure_run(line, size)[0]
        cx = x
        sp = self._space_w(size, word_spacing)
        for tok in self._tokens(line):
            if tok[0] == "space":
                cx += sp * tok[1]
            elif tok[0] == "word":
                if draw:
                    self._draw_run(tok[1], cx, y, size, xf)
                cx += self._measure_run(tok[1], size)[0]
            else:
                w = self._item_w(tok, size)
                if draw:
                    self._cursor = (cx, y, cx)
                    tok[1](self, tok[2], False)
                cx += w
        return cx - x

    def _wrap(self, s, max_w, size, word_spacing):
        """Greedy word-wrap into [[tokens...], ...] (one list per line)."""
        lines = []
        sp = self._space_w(size, word_spacing)
        for para in s.split("\n"):
            cur, x, pending, started = [], 0.0, 0.0, False
            for tok in self._tokens(para):
                if tok[0] == "space":
                    pending += sp * tok[1]
                    continue
                w = self._item_w(tok, size)
                if started and x + pending + w > max_w:
                    lines.append(cur)
                    cur, x, pending, started = [], 0.0, 0.0, False
                px = x + (pending if started else 0.0)
                cur.append((px, w, tok))
                x = px + w
                pending = 0.0
                started = True
            lines.append(cur)
        return lines

    def _layout(self, s, bounds, size, align_h, align_v, overflow, line_height, word_spacing, draw, xf):
        bx, by, bw, bh, _ = _xywh((bounds,))
        lines = self._wrap(s, bw, size, word_spacing)
        fh = self._line_height(size)
        adv = fh * line_height
        n = len(lines)
        total_h = (n - 1) * adv + fh
        truncate = False
        if overflow == image.ELLIPSES and adv > 0 and total_h > bh:
            fit = max(1, int((bh - fh) / adv) + 1)
            if n > fit:
                lines, truncate = lines[:fit], True
                total_h = (fit - 1) * adv + fh
        y = by
        if align_v == image.MIDDLE:
            y = by + (bh - total_h) / 2
        elif align_v == image.BOTTOM:
            y = by + bh - total_h
        y0 = y
        ew = self._measure_run("...", size)[0] if truncate else 0
        min_x, max_x = bx + bw, bx
        saved_clip = self._clip
        if draw and xf is None:
            sx0, sy0, sx1, sy1 = saved_clip
            self.clip = rect(bx, by, bw, bh)
            nx0, ny0, nx1, ny1 = self._clip
            nx0, ny0 = max(nx0, sx0), max(ny0, sy0)
            self._clip = (nx0, ny0, max(nx0, min(nx1, sx1)), max(ny0, min(ny1, sy1)))
        for i, line in enumerate(lines):
            lw = (line[-1][0] + line[-1][1]) if line else 0.0
            last_trunc = truncate and i == len(lines) - 1
            eff_w = lw + ew if last_trunc else lw
            ox = bx
            if align_h == image.CENTER:
                ox = bx + (bw - eff_w) / 2
            elif align_h == image.RIGHT:
                ox = bx + bw - eff_w
            min_x, max_x = min(min_x, ox), max(max_x, ox + eff_w)
            if draw:
                for px, _w, tok in line:
                    if tok[0] == "word":
                        self._draw_run(tok[1], ox + px, y, size, xf)
                    else:
                        self._cursor = (ox + px, y, ox + px)
                        tok[1](self, tok[2], False)
                if last_trunc:
                    self._draw_run("...", ox + lw, y, size, xf)
            y += adv
        if draw:
            self._clip = saved_clip
            self._cursor = (bx, y, bx)
        return rect(min_x, y0, max(0.0, max_x - min_x), total_h)

    @staticmethod
    def _text_args(args, kw):
        """Parse text()'s positional grammar → (mode, at, size)."""
        mode_, at, size = "caret", None, 0.0
        if args and isinstance(args[0], rect):
            mode_, at = "rect", args[0]
            size = float(args[1]) if len(args) > 1 else 0.0
        elif args and (hasattr(args[0], "x") or (isinstance(args[0], (tuple, list)) and len(args[0]) == 2)):
            x, y, _ = _xy(args)
            mode_, at = "at", (x, y)
            size = float(args[1]) if len(args) > 1 else 0.0
        elif len(args) >= 2:
            mode_, at = "at", (float(args[0]), float(args[1]))
            size = float(args[2]) if len(args) > 2 and args[2] is not None else 0.0
        elif len(args) == 1 and args[0] is not None:
            size = float(args[0])
        if kw.get("font_size") is not None:
            size = float(kw["font_size"])
        return mode_, at, size

    @_drawop
    def text(self, message, *args, **kw):
        s = str(message)
        mode_, at, size = self._text_args(args, kw)
        xf = kw.get("transform")
        if mode_ == "rect":
            align = kw.get("align")
            if isinstance(align, (tuple, list)):
                ah = align[0] if align else 0
                av = align[1] if len(align) > 1 else 0
            else:
                ah, av = (align or 0), 0
            bb = self._layout(s, at, size, ah, av, kw.get("overflow") or 0,
                              float(kw.get("line_height", 1)), float(kw.get("word_spacing", 1)), True, xf)
            return bb
        if mode_ == "at":
            self._cursor = (at[0], at[1], at[0])
        elif self._cursor is None:
            self._cursor = (0.0, 0.0, 0.0)
        bx, by = self._cursor[0], self._cursor[1]
        w, h = self._measure_lines(s, size)
        self._draw_lines(s, size, xf)
        return rect(bx, by, w, h)

    def _measure_lines(self, s, size):
        w = 0.0
        lines = s.split("\n")
        for line in lines:
            w = max(w, self._markup_line(line, 0, 0, size, None, draw=False))
        return w, self._line_height(size) * len(lines)

    def measure_text(self, message, *args, **kw):
        s = str(message)
        size = 0.0
        bounds = None
        if args and isinstance(args[0], rect):
            bounds = args[0]
            size = float(args[1]) if len(args) > 1 else 0.0
        elif len(args) == 1 and isinstance(args[0], (int, float)):
            size = float(args[0])
        elif args and args[-1] is not None and isinstance(args[-1], (int, float)) and len(args) in (3,):
            size = float(args[-1])
        if kw.get("font_size") is not None:
            size = float(kw["font_size"])
        if bounds is not None:
            bb = self._layout(s, bounds, size, 0, 0, 0, float(kw.get("line_height", 1)),
                              float(kw.get("word_spacing", 1)), False, None)
            return (bb.w, bb.h)
        w, h = self._measure_lines(s, size)
        if not self._font_is_vector():
            return (int(w), int(h))
        return (w, h)

    @staticmethod
    def _set_glyph_registry(registry):
        global _GLYPHS
        _GLYPHS = registry

    @staticmethod
    def add_glyph(name, fn):
        if fn is None:
            _GLYPHS.pop(name, None)
        else:
            _GLYPHS[name] = fn

    # ── blitting ─────────────────────────────────────────────────────
    def blit(self, src, *args, **kw):
        """blit(src, vec2) | blit(src, x, y) | blit(src, dst_rect[, filter])
        | blit(src, src_rect, dst_rect[, filter])."""
        sx, sy, sw, sh = 0, 0, src.width, src.height
        if args and isinstance(args[0], rect) and len(args) > 1 and isinstance(args[1], rect):
            sx, sy, sw, sh = int(args[0].x), int(args[0].y), int(args[0].w), int(args[0].h)
            d = args[1]
            dx, dy, dw, dh = d.x, d.y, d.w, d.h
        elif args and isinstance(args[0], rect):
            d = args[0]
            dx, dy, dw, dh = d.x, d.y, d.w, d.h
        else:
            dx, dy, _ = _xy(args)
            dw, dh = sw, sh
        dx, dy = int(math.floor(dx)), int(math.floor(dy))
        dw, dh = int(round(dw)), int(round(dh))
        if dw == 0 or dh == 0 or sw <= 0 or sh <= 0:
            return
        flip_x, flip_y = dw < 0, dh < 0
        if flip_x:
            dx, dw = dx + dw, -dw
        if flip_y:
            dy, dh = dy + dh, -dh
        cx0, cy0, cx1, cy1 = self._clip
        x0, y0 = max(cx0, dx), max(cy0, dy)
        x1, y1 = min(cx1, dx + dw), min(cy1, dy + dh)
        if x0 >= x1 or y0 >= y1:
            return
        # nearest-neighbour source indices for every destination pixel
        ii = np.arange(x0 - dx, x1 - dx)
        jj = np.arange(y0 - dy, y1 - dy)
        si = (ii * sw) // dw
        sj = (jj * sh) // dh
        if flip_x:
            si = sw - 1 - si
        if flip_y:
            sj = sh - 1 - sj
        si, sj = si + sx, sj + sy
        okx = (si >= 0) & (si < src.width)
        oky = (sj >= 0) & (sj < src.height)
        if not okx.any() or not oky.any():
            return
        part = src._arr[np.clip(sj, 0, src.height - 1)][:, np.clip(si, 0, src.width - 1)]
        if not (okx.all() and oky.all()):
            part = part.copy()
            part[~oky, :, 3] = 0
            part[:, ~okx, 3] = 0
        if self._alpha < 255:
            part = part.copy()
            part[..., 3] = (part[..., 3].astype(np.uint16) * self._alpha // 255).astype(np.uint8)
        dst = self._arr[y0:y1, x0:x1]
        if part[..., 3].min() == 255:
            dst[:] = part
        else:
            dst[:] = fx.over(dst, part)

    def _span_tex(self, src, p, length, uv0, uv1, vertical):
        x, y, _ = _xy((p,))
        u0, v0, _ = _xy((uv0,))
        u1, v1, _ = _xy((uv1,))
        n = int(round(length))
        if n <= 0 or src.width == 0 or src.height == 0:
            return
        t = (np.arange(n) + 0.5) / n
        su = np.clip((u0 + (u1 - u0) * t).astype(np.int64), 0, src.width - 1)
        sv = np.clip((v0 + (v1 - v0) * t).astype(np.int64), 0, src.height - 1)
        texels = src._arr[sv, su]
        k = np.arange(n)
        px = np.full(n, int(x)) if vertical else int(x) + k
        py = int(y) + k if vertical else np.full(n, int(y))
        cx0, cy0, cx1, cy1 = self._clip
        ok = (px >= cx0) & (px < cx1) & (py >= cy0) & (py < cy1)
        if not ok.any():
            return
        px, py, texels = px[ok], py[ok], texels[ok]
        dst = self._arr[py, px]
        self._arr[py, px] = fx.over(dst[None], texels[None])[0]

    def blit_vspan(self, src, p, length, uv0, uv1, filter=0):  # noqa: A002
        self._span_tex(src, p, length, uv0, uv1, True)

    def blit_hspan(self, src, p, length, uv0, uv1, filter=0):  # noqa: A002
        self._span_tex(src, p, length, uv0, uv1, False)

    # ── construction / IO ────────────────────────────────────────────
    @staticmethod
    def load(path_or_bytes, width=0, height=0):
        """Load a PNG/JPEG/GIF (path or bytes) into a new image."""
        import io as _io

        from PIL import Image as _PIL_Image
        try:
            src_obj = (_io.BytesIO(bytes(path_or_bytes)) if isinstance(path_or_bytes, (bytes, bytearray, memoryview))
                       else _resolve(path_or_bytes))
            with _PIL_Image.open(src_obj) as src:
                frames = getattr(src, "n_frames", 1)
                if frames > 1 and getattr(src, "format", "") == "GIF":
                    parts = []
                    for fi in range(frames):
                        src.seek(fi)
                        parts.append(np.asarray(src.convert("RGBA"), dtype=np.uint8))
                    img = image(1, 1, _view=np.ascontiguousarray(np.concatenate(parts, axis=1)))
                    img._gif_frames = frames
                    return img
                rgba = src.convert("RGBA")
                if width and height:
                    rgba = rgba.resize((int(width), int(height)))
                return image(1, 1, _view=np.array(rgba, dtype=np.uint8))
        except Exception as e:  # noqa: BLE001
            if isinstance(path_or_bytes, str):
                raise OSError(f"image.load: cannot open {path_or_bytes}: {e}") from None
            raise

    def load_into(self, path_or_bytes):
        self.blit(image.load(path_or_bytes), vec2(0, 0))

    @staticmethod
    def qr(text, ecc=1, border=4):
        """QR code as a two-colour image (one pixel per module)."""
        try:
            import qrcode  # type: ignore
        except ImportError:
            trace_log("badgeware", "image.qr: qrcode package not installed; drawing placeholder")
            size = 21 + border * 2
            img = image(size, size)
            img.pen = color.rgb(255, 255, 255)
            img.clear()
            img.pen = color.rgb(0, 0, 0)
            img.rectangle(border, border, 21, 21)
            return img
        q = qrcode.QRCode(border=border, error_correction=[1, 0, 3, 2][max(0, min(3, ecc))])
        q.add_data(text)
        q.make(fit=True)
        m = np.array(q.get_matrix(), dtype=bool)
        arr = np.full(m.shape + (4,), 255, np.uint8)
        arr[m, :3] = 0
        return image(1, 1, _view=arr)

    def window(self, *args):
        x, y, w, h, _ = _xywh(args)
        x, y = int(x), int(y)
        x0, y0 = max(0, x), max(0, y)
        w = max(0, min(int(w) - (x0 - x), self.width - x0))
        h = max(0, min(int(h) - (y0 - y), self.height - y0))
        v = image(w, h, _view=self._arr[y0:y0 + h, x0:x0 + w])
        v.font = self._font
        v.pen = self._pen
        v.antialias = self.antialias
        return v

    def spritesheet(self, cols=0, rows=0):
        if not cols and not rows and getattr(self, "_gif_frames", 0):
            return spritesheet(self, self._gif_frames, 1)
        return spritesheet(self, cols, rows)

    # ── filters (rewrite pixels in place, inside the clip) ───────────
    def _write_clip(self, new):
        x0, y0, x1, y1 = self._clip
        self._arr[y0:y1, x0:x1] = new[y0:y1, x0:x1]

    def _filter(self, kind, **params):
        saved = self._pen, self._alpha
        self._alpha = 255
        self.pen = _Brush(kind, **params)
        try:
            self.rectangle(0, 0, self.width, self.height)
        finally:
            self._pen, self._alpha = saved
            self._sync_pen()

    def blur(self, radius=1, strength=1.0):
        r = float(radius) * float(strength)
        if r > 0:
            self._write_clip(fx.gaussian(self._arr, r))

    def bloom(self, threshold=180, intensity=150, radius=4.0, strength=1.0):
        self._write_clip(fx.bloom(self._arr, threshold, intensity, radius, strength))

    def edgeglow(self, strength=220):
        self._write_clip(fx.edgeglow(self._arr, strength))

    def wave(self, horizontal=4, vertical=4, strength=1.0, bilinear=False):
        self._write_clip(fx.wave(self._arr, horizontal, vertical, strength, bilinear))

    def zoom(self, strength=200):
        self._write_clip(fx.zoom(self._arr, strength))

    def dither(self):
        self._filter("dither")

    def onebit(self):
        self.threshold(128, color.rgb(0, 0, 0), color.rgb(255, 255, 255))

    def monochrome(self):
        self._filter("monochrome")

    def invert(self):
        self._filter("invert")

    def threshold(self, level, lo, hi):
        self._filter("threshold", level=level, lo=lo, hi=hi)

    def saturation(self, amount):
        self._filter("saturation", amount=amount)

    def contrast(self, amount):
        self._filter("contrast", amount=amount)

    def duotone(self, shadow, highlight):
        self._filter("duotone", shadow=shadow, highlight=highlight)

    def crt(self, spacing, darkness, strength=1.0):
        self._filter("crt", spacing=spacing, darkness=darkness, strength=int(strength * 256))

    def grid(self, spacing, darkness, strength=1.0):
        self._filter("grid", spacing=spacing, darkness=int(darkness * strength))

    def vignette(self, strength):
        self._filter("vignette", strength=strength)

    def gameboy(self):
        self._filter("palette_dither", palette=fx.GAMEBOY, strength=30)
        self._filter("grid", spacing=2, darkness=22)

    def noise(self, amount, interval=0, strength=1.0):
        self._filter("noise", amount=int(amount * strength), interval=interval)

    def glitch(self, amount, strength=1.0):
        self._filter("glitch", amount=int(amount * strength))

    def oilpaint(self, radius, strength=255):
        self._filter("oilpaint", radius=radius, strength=strength)

    def cga(self):
        self._filter("palette_dither", palette=fx.CGA, strength=16)
        self.bloom(50, 220, 4)
        self._filter("crt", spacing=2, darkness=70, strength=256)

    def palette_dither(self, palette, strength=64):  # noqa: F811 — shadows the class name, like upstream
        self._filter("palette_dither", palette=list(palette), strength=strength)

    def phosphor(self, tint):
        self._filter("phosphor", tint=tint)
        self._filter("crt", spacing=2, darkness=50, strength=256)
        self.bloom(35, 420, 7)

    def synthwave(self):
        self._filter("palette_dither", palette=fx.SYNTHWAVE, strength=20)
        self.bloom(100, 320, 6)

    def c64(self):
        self._filter("saturation", amount=280)
        self._filter("palette_dither", palette=fx.C64, strength=40)

    def nightvision(self):
        self._filter("nightvision")

    def chromatic(self, offset, strength=1.0):
        self._filter("chromatic", offset=int(offset * strength))


def _c8(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def _rgb24(c):
    return (int(c) >> 8) & 0xFFFFFF


def _color_to_rgb24(c):
    """v2-era helper: packed RGBA int → 24-bit RGB."""
    return _rgb24(c) if isinstance(c, int) else 0xFFFFFF


# ── text helpers (badgeware/text.py) ─────────────────────────────────
_SPRITES: dict = {}


def _pen_glyph(img, params, measure):
    if measure:
        return 0
    img.pen = color.rgb(*(int(c) for c in params))
    return None


def _sprite_glyph(img, params, measure):
    spr = _SPRITES[params[0]]
    if measure:
        return spr.width
    img.blit(spr, img.cursor)
    return None


def add_sprite(name, img):
    _SPRITES[name] = img


class _text:
    """`text` builtin: `text.scroll(...)` (badgeware/text.py)."""

    @staticmethod
    def scroll(text, font_face=None, font_size=None, target=None, speed=25, gap=None, align="middle"):
        font_face = font_face or font.sins
        is_vector = isinstance(font_face, vector_font)
        if is_vector and font_size is None:
            raise ValueError("scroll_text: vector fonts require a font_size")
        if not is_vector and font_size is None:
            font_size = 1
        target = target or builtins.screen
        target.font = font_face
        tw, th = target.measure_text(text, font_size)
        if is_vector:
            th = font_size
        scroll_distance = tw + (gap if isinstance(gap, int) else target.width)
        t_start = badge.ticks
        offset_y = align if isinstance(align, int) else 0
        if align == "middle":
            offset_y = (target.height - th) // 2
        if align == "bottom":
            offset_y = target.height - th
        offset = vec2(0, offset_y)

        def update():
            td = (badge.ticks - t_start) / (1000 / speed)
            progress = td / scroll_distance
            td = (td % scroll_distance) / scroll_distance
            if isinstance(gap, int):
                offset.x = -scroll_distance * td
            else:
                offset.x = target.width - (scroll_distance * td)
            target.font = font_face
            target.text(text, offset, font_size)
            if isinstance(gap, int):
                while offset.x + tw < target.width:
                    offset.x += tw + gap
                    target.text(text, offset, font_size)
            return progress

        return update


text = _text
GLYPH_RENDERERS = {"pen": _pen_glyph, "sprite": _sprite_glyph}
image._set_glyph_registry(GLYPH_RENDERERS)


def scroll_text(text_, font_face=None, bg=None, fg=None, target=None, speed=25,
                continuous=False, font_size=None):
    """v2-era `scroll_text(...)` builtin, routed through text.scroll."""
    upd = _text.scroll(text_, font_face, font_size, target, speed)
    tgt = target or builtins.screen

    def update():
        if bg is not None:
            tgt.pen = bg
            tgt.clear()
        if fg is not None:
            tgt.pen = fg
        return upd()

    return update


# ── State (badgeware/state.py) — in-memory per emulator session ──────
class State:
    _store: dict = {}

    @staticmethod
    def delete(app):
        State._store.pop(app, None)

    @staticmethod
    def save(app, data):
        import json
        State._store[app] = json.loads(json.dumps(data))

    @staticmethod
    def modify(app, data):
        state = {}
        State.load(app, state)
        state.update(data)
        State.save(app, state)

    @staticmethod
    def load(app, defaults):
        data = State._store.get(app)
        if isinstance(data, dict):
            defaults.update(data)
            return True
        State.save(app, defaults)
        return False


def free(message=""):
    """badgeware/memory.py `free()` — report (fake) free memory."""
    print(f"{message}: 256kb")


# ── display, badge ───────────────────────────────────────────────────
class _Display:
    """The panel behind `screen`: `display.update()` composites the
    screen's logical framebuffer onto the panel (2x upscale for Tufty
    LORES, box-downsample for Blinky supersampling) and pushes it."""

    def __init__(self):
        self._screen = None
        self._pg = None
        self._native = (320, 240)
        self._ss = 1

    def bind(self, screen_image, pg, native):
        self._screen = screen_image
        self._pg = pg
        self._native = native

    @property
    def WIDTH(self):
        return self._screen.width if self._screen else self._native[0]

    @property
    def HEIGHT(self):
        return self._screen.height if self._screen else self._native[1]

    @property
    def SCALE(self):
        return self._ss

    def update(self, *args):
        scr, pg = self._screen, self._pg
        if scr is None or pg is None:
            return
        nw, nh = self._native
        arr = scr._arr
        sw, sh = scr.width, scr.height
        # composite over black (the panel has no alpha)
        a = arr[..., 3:4].astype(np.uint32)
        rgb = arr[..., :3].astype(np.uint32)
        if a.min() < 255:
            rgb = rgb * a // 255
        if (sw, sh) == (nw, nh):
            pass
        elif sw * 2 == nw and sh * 2 == nh:
            rgb = np.repeat(np.repeat(rgb, 2, 0), 2, 1)
        elif sw % nw == 0 and sh % nh == 0:
            fy, fx_ = sh // nh, sw // nw
            rgb = rgb.reshape(nh, fy, nw, fx_, 3).mean((1, 3)).astype(np.uint32)
        else:
            ys = np.arange(nh) * sh // nh
            xs = np.arange(nw) * sw // nw
            rgb = rgb[ys][:, xs]
        packed = (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]
        pg._buffer = packed.tolist()
        pg.update()

    def set_backlight(self, value):
        pass

    backlight = set_backlight
    set_brightness = set_backlight

    def fullres(self, on):
        pass

    def set_vsync(self, on):
        pass

    def set_framerate(self, fps):
        pass

    def speed(self, value=None):
        pass

    def blocking(self, value=None):
        pass

    def set_supersample(self, factor):
        self._ss = max(1, int(factor))

    def measure_text(self, s, *args):
        return builtins.screen.measure_text(s, *args)[0]


display = _Display()


class _Badge:
    """Badge input + system module (badgeware/badge.py).

    Edge state (pressed/released) is computed by diffing `held` between
    successive `poll()` calls. Held state reads from the emulator's
    shared button registry (mocks/machine.py keeps it in get_state()).
    """

    def __init__(self):
        self._ticks_start_ms = _time.time() * 1000
        self._last_poll_ticks = 0
        self._ticks_delta = 16
        self._prev_held: set = set()
        self._held: set = set()
        self._pressed: set = set()
        self._released: set = set()
        self.default_clear: Optional[int] = None
        self.default_pen: int = color.white
        self._mode = LORES | VSYNC
        self._model = "tufty"
        self._case_light_values = [0.0, 0.0, 0.0, 0.0]
        self.first_update = True

    @property
    def ticks(self):
        return int(_time.time() * 1000 - self._ticks_start_ms)

    @property
    def ticks_delta(self):
        return self._ticks_delta

    def poll(self):
        now = self.ticks
        self._ticks_delta = max(1, now - self._last_poll_ticks) if self._last_poll_ticks else 16
        self._last_poll_ticks = now
        new_held = _raw_held_buttons()
        self._pressed = new_held - self._prev_held
        self._released = self._prev_held - new_held
        self._held = new_held
        self._prev_held = new_held

    def pressed(self, button=None):
        if button is None:
            return self._pressed
        return button in self._pressed

    def held(self, button=None):
        if button is None:
            return self._held
        return button in self._held

    def released(self, button=None):
        if button is None:
            return self._released
        return button in self._released

    def changed(self, button=None):
        ch = self._pressed | self._released
        if button is None:
            return ch
        return button in ch

    def clear(self):
        scr = getattr(builtins, "screen", None)
        if scr is None:
            return True
        if self.default_clear is not None:
            scr.pen = self.default_clear
            scr.clear()
        scr.pen = self.default_pen
        scr._cursor = (0.0, 0.0, 0.0)
        return True

    def update(self):
        display.update()
        self.poll()
        self.first_update = False

    def mode(self, mode_value=None):
        if mode_value is None:
            return self._mode
        self._mode = mode_value
        scr = getattr(builtins, "screen", None)
        if scr is None or not getattr(scr, "_is_screen", False):
            return None
        nw, nh = display._native
        if self._model == "tufty":
            w, h = (nw, nh) if mode_value & HIRES else (nw // 2, nh // 2)
        elif self._model == "blinky":
            display.set_supersample((mode_value >> 12) or 1)
            w, h = nw * display._ss, nh * display._ss
        else:
            w, h = nw, nh
        if (w, h) != (scr.width, scr.height):
            scr._resize(w, h)
        return None

    def resolution(self):
        return display.WIDTH, display.HEIGHT

    def battery_voltage(self):
        return 4.0

    def battery_level(self):
        return 80

    def usb_connected(self):
        return True

    def is_charging(self):
        return False

    def light_level(self):
        return 32768

    def disk_free(self, mountpoint="/system"):
        return 8 * 1024 * 1024, 1024 * 1024, 7 * 1024 * 1024

    def pressed_to_wake(self, button):
        return False

    def wake_reason(self):
        return 0

    def woken_by_button(self):
        return False

    def woken_by_reset(self):
        return True

    def sleep(self, duration=None):
        """Deep sleep — in the emulator, block until a button is pressed (or timeout)."""
        wait_for_button_or_alarm(timeout=duration if duration is not None else 30_000)

    def caselights(self, *args):
        """Get/set the four rear lighting zones (0.0..1.0 each)."""
        if args:
            if len(args) == 1:
                self._case_light_values = [float(args[0])] * 4
            else:
                self._case_light_values = [float(a) for a in args[:4]]
            get_state()["case_lights"] = list(self._case_light_values)
        return list(self._case_light_values)


badge = _Badge()


class _IO:
    """Blinky-style property-based input shim (`BUTTON_A in io.pressed`)
    for the legacy apps in apps/blinky/."""

    BUTTON_A = BUTTON_A
    BUTTON_B = BUTTON_B
    BUTTON_C = BUTTON_C
    BUTTON_UP = BUTTON_UP
    BUTTON_DOWN = BUTTON_DOWN
    BUTTON_HOME = BUTTON_HOME

    @property
    def pressed(self):
        return badge._pressed

    @property
    def held(self):
        return badge._held

    @property
    def released(self):
        return badge._released

    @property
    def ticks(self):
        return badge.ticks

    def poll(self):
        badge.poll()


io = _IO()


# ── Main loop and helpers ────────────────────────────────────────────
class run:
    """Badgeware main loop — `run(update)` drives frames until update()
    returns non-None (kept in `.result`); `run(update, duration=ms)` stops
    after that long. `loop` is the active run (for `loop.ticks`)."""

    def __init__(self, *args, duration=None, init=None, on_exit=None, auto_clear=True):
        self.start = badge.ticks
        self.duration = duration
        self.result = None
        self._init = init
        self._on_exit = on_exit
        self._auto_clear = auto_clear
        if len(args) == 1 and callable(args[0]):
            self(args[0])

    @property
    def ticks(self):
        return badge.ticks - self.start

    @property
    def progress(self):
        return 0 if self.duration is None else self.ticks / self.duration

    def __call__(self, update_fn, init=None, on_exit=None, auto_clear=True):
        st = get_state()
        init = init or self._init
        on_exit = on_exit or self._on_exit
        if init:
            init()
        # E-ink (Badger) firmware's run() neither clears nor refreshes —
        # apps call badge.update() themselves (a refresh takes ~500ms).
        dev = st.get("device")
        is_eink = getattr(dev, "is_eink", False)

        from emulator.mocks.base import honor_sleep
        parent = getattr(builtins, "loop", None)
        builtins.loop = self
        badge.poll()
        self.start = badge.ticks
        try:
            while st.get("running", True):
                honor_sleep()
                max_frames = st.get("max_frames", 0)
                if max_frames > 0 and st.get("frame_count", 0) >= max_frames:
                    break
                if auto_clear and not is_eink:
                    badge.clear()
                result = update_fn()
                if result is not None:
                    self.result = result
                    return self
                if not is_eink:
                    display.update()
                badge.poll()
                if self.duration is not None and self.ticks >= self.duration:
                    return self
                _time.sleep(0.016)
        except KeyboardInterrupt:
            pass
        finally:
            builtins.loop = parent
            if on_exit:
                on_exit()
        return self


def launch(path):
    """Run an app by executing its __init__.py with badgeware builtins set.

    Upstream's launch does `__import__(path)` on a slash path, which only
    works on MicroPython. We resolve the path, put the host directory on
    sys.path, and exec the __init__.py in a fresh globals dict.
    """
    import sys

    local_dir = _resolve(path)
    if not os.path.isdir(local_dir):
        raise ModuleNotFoundError(f"launch: no app at {path} (resolved {local_dir})")

    init_py = os.path.join(local_dir, "__init__.py")
    if not os.path.exists(init_py):
        raise ModuleNotFoundError(f"launch: {path} has no __init__.py")

    os.chdir(path)
    sys.path.insert(0, local_dir)
    sys.path.insert(0, path)
    try:
        with open(init_py, "rb") as f:
            code = compile(f.read(), init_py, "exec")
        g = {"__name__": "__main__", "__file__": init_py}
        exec(code, g)
        on_exit = g.get("on_exit")
        return on_exit() if callable(on_exit) else on_exit
    finally:
        for p in (path, local_dir):
            if sys.path and sys.path[0] == p:
                sys.path.pop(0)


# ── MicroPython import semantics ─────────────────────────────────────
# Badgeware apps rely on two MicroPython behaviours CPython lacks:
#   * `__import__("/system/apps/foo/bar")` imports a module by path;
#   * a package's `__path__` is a *string* ("/system/apps/foo/pkg"), so
#     apps do `os.listdir(__path__)` and `__path__ + "/" + name`.
# `_MicroPythonFinder` (installed by install_badgeware) provides both.

class _MPPath(str):
    """A package `__path__` that is the device path as a string but
    iterates as the host directory, so CPython can still import
    submodules from it."""

    def __new__(cls, device_path, host_path):
        obj = str.__new__(cls, device_path)
        obj._host = host_path
        return obj

    def __iter__(self):
        return iter([self._host])

    def __len__(self):  # importlib treats __path__ as a sequence
        return 1


def _device_path(host_dir):
    """Map a host directory back to its /system/... device path."""
    from emulator.mocks import _user_apps_root
    host_dir = os.path.realpath(host_dir)
    repo = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
    roots = [os.path.join(repo, "apps")]
    if _user_apps_root:
        roots.insert(0, os.path.realpath(_user_apps_root))
    roots += [os.path.join(repo, "vendor", b, "firmware", "apps")
              for b in ("tufty2350", "badger2350", "blinky2350")]
    for root in roots:
        if host_dir == root or host_dir.startswith(root + os.sep):
            return "/system/apps" + host_dir[len(root):].replace(os.sep, "/")
    return None


class _MPLoader:
    def __init__(self, loader, device_path, host_path):
        self._loader, self._dev, self._host = loader, device_path, host_path

    def create_module(self, spec):
        return self._loader.create_module(spec)

    def exec_module(self, module):
        module.__path__ = _MPPath(self._dev, self._host)
        self._loader.exec_module(module)


class _MicroPythonFinder:
    """sys.meta_path finder for slash-path imports and str `__path__`."""

    def find_spec(self, fullname, path=None, target=None):
        import importlib.machinery
        import importlib.util

        if "/" in fullname:
            # _translate_path only maps paths that exist, so resolve the
            # concrete file names rather than the bare module path.
            py = _resolve(fullname + ".py")
            if py != fullname + ".py" or not fullname.startswith("/system"):
                if os.path.isfile(py):
                    return importlib.util.spec_from_file_location(fullname, py)
            init = _resolve(fullname + "/__init__.py")
            local = os.path.dirname(init)
            if init != fullname + "/__init__.py" and os.path.isfile(init):
                spec = importlib.util.spec_from_file_location(fullname, init, submodule_search_locations=[local])
                spec.loader = _MPLoader(spec.loader, fullname, local)
                return spec
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not spec.submodule_search_locations or not spec.origin:
            return spec
        host = os.path.dirname(spec.origin)
        dev = _device_path(host)
        if dev is not None and spec.loader is not None:
            spec.loader = _MPLoader(spec.loader, dev, host)
        return spec


def _install_import_hook():
    import sys
    if not any(isinstance(f, _MicroPythonFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _MicroPythonFinder())


def reset():
    get_state()["running"] = False


def clear_running():
    """Upstream resets the saved "running app" on cold boot; no-op here."""


def _raw_held_buttons():
    """Snapshot held buttons straight from the shared button registry."""
    held = set()
    for pin, btn in get_state().get("buttons", {}).items():
        if pin in _PIN_TO_BUTTON and getattr(btn, "_pressed", False):
            held.add(_PIN_TO_BUTTON[pin])
    return held


def wait_for_button_or_alarm(timeout=30_000):
    """Block until a button state changes, the RTC alarm fires, or timeout.

    Must NOT call badge.poll(): that would consume the press edge before
    the run loop's poll() sees it. We watch the raw registry instead.
    Headless mode has no input source, so return immediately.
    """
    from emulator.mocks.base import honor_sleep

    if get_state().get("headless"):
        return

    timeout_s = min((timeout or 30_000) / 1000.0, 30.0)
    deadline = _time.time() + timeout_s
    entry_held = _raw_held_buttons()
    while get_state().get("running", True):
        st = get_state()
        if st.get("sleeping"):
            honor_sleep()
            entry_held = _raw_held_buttons()
            deadline = _time.time() + timeout_s
            continue
        if st.pop("reset_requested", False):
            from emulator.mocks.machine import _MachineResetError
            raise _MachineResetError()
        if _raw_held_buttons() != entry_held:
            break
        if _time.time() >= deadline:
            break
        _time.sleep(0.02)


class _RTC:
    """Stub RTC (badgeware/rtc.py surface)."""

    def __init__(self):
        self._alarm_set = False

    def datetime(self, dt=None):
        if dt is not None:
            return None
        t = _time.localtime()
        if isinstance(t, tuple):
            return t[:7]
        return (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, t.tm_wday)

    def alarm_status(self):
        return False

    def clear_alarm(self):
        self._alarm_set = False

    clear_alarm_flag = clear_alarm

    def set_alarm(self, *args, **kwargs):
        self._alarm_set = True

    def update_time(self):
        pass

    def time_from_ntp(self, *args, **kwargs):
        return True

    def rtc_to_localtime(self, *args, **kwargs):
        pass

    def localtime_to_rtc(self, *args, **kwargs):
        pass

    def enable_timer_interrupt(self, enable=True):
        pass

    def set_timer(self, seconds):
        pass

    def clear_timer_flag(self):
        pass

    def timer_elapsed(self):
        return False


rtc = _RTC()


def fatal_error(title, error):
    print(f"FATAL: {title}\n{error}")


# ── Builtins wiring ──────────────────────────────────────────────────
def install_badgeware():
    """Create the screen, bind the display, install builtins.

    Reads the panel size from the active emulator device so the same shim
    works for Tufty 2350 (320x240, LORES by default), Badger 2350 (e-ink,
    always native) and Blinky 2350 (LED matrix, optional supersampling).
    """
    dev = get_state().get("device")
    width = getattr(dev, "display_width", 320) if dev else 320
    height = getattr(dev, "display_height", 240) if dev else 240
    dev_name = type(dev).__name__.lower() if dev else ""
    is_eink = getattr(dev, "is_eink", False) or "badger" in dev_name
    model = "badger" if is_eink else "blinky" if "blinky" in dev_name else "tufty"

    set_palette_variant(tufty=(model == "tufty"))
    pg = PicoGraphics(display=DISPLAY_TUFTY_2350, width=width, height=height)
    badge._model = model
    # Upstream boot defaults (badgeware/__init__.py): run() clears every
    # frame with default_clear. Badger's e-ink is black on white.
    if model == "badger":
        badge.default_pen, badge.default_clear = color.black, color.white
    else:
        badge.default_pen, badge.default_clear = color.white, color.black
    display._ss = 1

    w, h = (width // 2, height // 2) if model == "tufty" else (width, height)
    screen_image = image(w, h)
    screen_image._resize(w, h)
    screen_image._is_screen = True
    display.bind(screen_image, pg, (width, height))
    builtins.screen = screen_image
    badge._mode = (LORES | VSYNC) if model == "tufty" else (HIRES | VSYNC)
    screen_image.font = font.sins if os.path.isfile(_resolve("/rom/fonts/sins.ppf")) else pixel_font("sins")

    g = builtins.__dict__
    g.update(
        display=display, badge=badge, rtc=rtc,
        # picovector module contents
        color=color, brush=brush, shape=shape, image=image, rect=rect,
        vec2=vec2, mat3=mat3, palette=palette, tween=tween, algorithm=algorithm,
        spritesheet=spritesheet, font=font, pixel_font=pixel_font,
        vector_font=vector_font,
        # badgeware helpers
        run=run, launch=launch, reset=reset, loop=None, fatal_error=fatal_error,
        clear_running=clear_running, wait_for_button_or_alarm=wait_for_button_or_alarm,
        text=text, add_glyph=image.add_glyph, add_sprite=add_sprite,
        clamp=clamp, rnd=rnd, frnd=frnd, State=State, free=free,
        # v2-era names
        SpriteSheet=SpriteSheet, rom_font=rom_font, set_brightness=set_brightness,
        mode=mode, scroll_text=scroll_text, load_font=load_font,
        # buttons / modes / constants
        BUTTON_A=BUTTON_A, BUTTON_B=BUTTON_B, BUTTON_C=BUTTON_C,
        BUTTON_UP=BUTTON_UP, BUTTON_DOWN=BUTTON_DOWN, BUTTON_HOME=BUTTON_HOME,
        HIRES=HIRES, LORES=LORES, VSYNC=VSYNC, FAST_UPDATE=FAST_UPDATE,
        FULL_UPDATE=FULL_UPDATE, MEDIUM_UPDATE=MEDIUM_UPDATE,
        NON_BLOCKING=NON_BLOCKING, DITHER=DITHER, SS_X2=SS_X2, SS_X4=SS_X4,
        OFF=image.OFF, X2=image.X2, X4=image.X4,
        LEFT=image.LEFT, CENTER=image.CENTER, RIGHT=image.RIGHT,
        TOP=image.TOP, MIDDLE=image.MIDDLE, BOTTOM=image.BOTTOM,
        CLIP=image.CLIP, ELLIPSES=image.ELLIPSES,
    )

    # Some apps `from picovector import algorithm` etc. The emulator's
    # `picovector` module is the Presto-era PicoVector mock; graft the v3
    # names onto it (without clobbering anything) so both styles import.
    from emulator.mocks import picovector as _pv_mod
    for _name in ("vec2", "rect", "mat3", "color", "brush", "shape", "image", "font",
                  "pixel_font", "vector_font", "palette", "spritesheet", "algorithm", "tween"):
        if not hasattr(_pv_mod, _name):
            setattr(_pv_mod, _name, g[_name])

    _install_import_hook()

    # `micropython` is a real module on-device.
    import micropython as _micropython_mod  # type: ignore
    builtins.micropython = _micropython_mod

    def file_exists(p):
        try:
            return os.path.exists(_resolve(p))
        except Exception:  # noqa: BLE001
            return False

    def is_dir(p):
        try:
            return os.path.isdir(_resolve(p))
        except Exception:  # noqa: BLE001
            return False

    builtins.file_exists = file_exists
    builtins.is_dir = is_dir
    import sys as _sys
    _mod = _sys.modules[__name__]
    _mod.file_exists = file_exists
    _mod.is_dir = is_dir

    # Pimoroni's `secrets` wraps /system/secrets.py and adds require().
    # CPython has a stdlib `secrets`, so monkey-patch rather than shadow it,
    # with placeholder credentials so WiFi-gated apps get past the check.
    import secrets as _secrets

    _secrets.WIFI_SSID = getattr(_secrets, "WIFI_SSID", "emulator")
    _secrets.WIFI_PASSWORD = getattr(_secrets, "WIFI_PASSWORD", "emulator")
    _secrets.WIFI_COUNTRY = getattr(_secrets, "WIFI_COUNTRY", "US")
    _secrets.LAT = getattr(_secrets, "LAT", 51.5074)
    _secrets.LON = getattr(_secrets, "LON", -0.1278)

    def _require(*keys):
        for k in keys:
            if getattr(_secrets, k, None) in (None, ""):
                setattr(_secrets, k, "emulator")

    if not hasattr(_secrets, "require"):
        _secrets.require = _require
