"""PicoVector v3 value types for the badgeware mock.

Reimplements the non-rendering half of upstream's ``picovector`` module
(see ``vendor/picovector-micropython/api/*.py`` for the reference API):
``vec2``, ``rect``, ``mat3``, ``color``, ``brush``, ``palette``, ``tween``
and ``algorithm``. Rendering types (``image``, ``shape``, fonts) live in
``badgeware_tufty.py`` next to the framebuffer they draw into.

Design notes:

* ``color`` is an ``int`` subclass holding packed ``0xRRGGBBAA``. The
  renderer reads pens with plain bit-shifts, so colours from v2-era apps
  (which were bare ints) and v3 colour objects flow through the same
  code path. The arithmetic dunders follow upstream (``c + 20`` lightens),
  not int semantics.
* ``brush`` instances are ``_Brush`` objects with a ``kind``. The renderer
  asks ``brush.sampler(...)`` for a ``fn(x, y, dst) -> rgb24 | None``
  per-pixel function, so gradients, patterns, image textures, erase and
  the filter brushes (lighten/darken/blur/...) all share one fill path.
* ``mat3`` rotates in **degrees** and mutates in place, like upstream.
"""

from __future__ import annotations

import colorsys
import math

from emulator.mocks.base import trace_log


def _xy(args, i=0):
    """Read an XY pseudo-arg (a vec2 / 2-sequence, or two numbers) at
    args[i]. Returns (x, y, next_index)."""
    a = args[i]
    if hasattr(a, "x") and hasattr(a, "y") and not isinstance(a, rect):
        return float(a.x), float(a.y), i + 1
    if isinstance(a, (tuple, list)) and len(a) == 2:
        return float(a[0]), float(a[1]), i + 1
    return float(a), float(args[i + 1]), i + 2


def _xywh(args, i=0):
    """Read an XYWH pseudo-arg (a rect, or four numbers) at args[i]."""
    a = args[i]
    if isinstance(a, rect):
        return float(a.x), float(a.y), float(a.w), float(a.h), i + 1
    if isinstance(a, (tuple, list)) and len(a) == 4:
        return float(a[0]), float(a[1]), float(a[2]), float(a[3]), i + 1
    return float(a), float(args[i + 1]), float(args[i + 2]), float(args[i + 3]), i + 4


# ── vec2 ─────────────────────────────────────────────────────────────
class vec2:
    """2D vector / point."""

    __slots__ = ("x", "y")

    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

    def length(self):
        return math.hypot(self.x, self.y)

    def length_squared(self):
        return self.x * self.x + self.y * self.y

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def cross(self, o):
        return self.x * o.y - self.y * o.x

    def distance(self, o):
        return math.hypot(self.x - o.x, self.y - o.y)

    def distance_squared(self, o):
        dx, dy = self.x - o.x, self.y - o.y
        return dx * dx + dy * dy

    def angle(self):
        return math.atan2(self.y, self.x)

    def angle_to(self, o):
        return math.atan2(self.cross(o), self.dot(o))

    def normalized(self):
        n = self.length()
        return vec2(self.x / n, self.y / n) if n else vec2(0, 0)

    def perpendicular(self):
        return vec2(-self.y, self.x)

    def abs(self):
        return vec2(abs(self.x), abs(self.y))

    def rotated(self, angle):
        c, s = math.cos(angle), math.sin(angle)
        return vec2(self.x * c - self.y * s, self.x * s + self.y * c)

    def lerp(self, o, t):
        return vec2(self.x + (o.x - self.x) * t, self.y + (o.y - self.y) * t)

    def reflect(self, n):
        d = 2 * self.dot(n)
        return vec2(self.x - d * n.x, self.y - d * n.y)

    def clamp_length(self, max_length):
        n = self.length()
        if n <= max_length or n == 0:
            return vec2(self.x, self.y)
        k = max_length / n
        return vec2(self.x * k, self.y * k)

    def transform(self, m):
        self.x, self.y = m.apply(self.x, self.y)

    @staticmethod
    def _parts(o):
        if isinstance(o, vec2):
            return o.x, o.y
        return o, o

    def __add__(self, o):
        ox, oy = self._parts(o)
        return vec2(self.x + ox, self.y + oy)

    __radd__ = __add__

    def __sub__(self, o):
        ox, oy = self._parts(o)
        return vec2(self.x - ox, self.y - oy)

    def __mul__(self, o):
        ox, oy = self._parts(o)
        return vec2(self.x * ox, self.y * oy)

    __rmul__ = __mul__

    def __truediv__(self, o):
        ox, oy = self._parts(o)
        return vec2(self.x / ox, self.y / oy)

    def __neg__(self):
        return vec2(-self.x, -self.y)

    def __iadd__(self, o):
        ox, oy = self._parts(o)
        self.x += ox
        self.y += oy
        return self

    def __isub__(self, o):
        ox, oy = self._parts(o)
        self.x -= ox
        self.y -= oy
        return self

    def __imul__(self, o):
        ox, oy = self._parts(o)
        self.x *= ox
        self.y *= oy
        return self

    def __itruediv__(self, o):
        ox, oy = self._parts(o)
        self.x /= ox
        self.y /= oy
        return self

    def __eq__(self, o):
        return isinstance(o, vec2) and self.x == o.x and self.y == o.y

    def __ne__(self, o):
        return not self.__eq__(o)

    __hash__ = None

    def __iter__(self):
        yield self.x
        yield self.y

    def __getitem__(self, i):
        return (self.x, self.y)[i]

    def __len__(self):
        return 2

    def __repr__(self):
        return f"vec({self.x:f}, {self.y:f})"


# ── rect ─────────────────────────────────────────────────────────────
class rect:
    """Axis-aligned rectangle: rect(), rect(rect) or rect(x, y, w, h)."""

    __slots__ = ("x", "y", "w", "h")

    def __init__(self, *args):
        if not args:
            self.x = self.y = self.w = self.h = 0
        elif len(args) == 1:
            s = args[0]
            self.x, self.y, self.w, self.h = s.x, s.y, s.w, s.h
        else:
            self.x, self.y, self.w, self.h = args[:4]

    # aliases
    @property
    def l(self):  # noqa: E743
        return self.x

    @l.setter
    def l(self, v):  # noqa: E743
        self.x = v

    @property
    def t(self):
        return self.y

    @t.setter
    def t(self, v):
        self.y = v

    @property
    def r(self):
        return self.x + self.w

    @r.setter
    def r(self, v):
        self.w = v - self.x

    @property
    def b(self):
        return self.y + self.h

    @b.setter
    def b(self, v):
        self.h = v - self.y

    def deflate(self, a1, a2=None):
        a2 = a1 if a2 is None else a2
        self.x += a1
        self.y += a2
        self.w -= 2 * a1
        self.h -= 2 * a2
        return self

    def inflate(self, a1, a2=None):
        a2 = a1 if a2 is None else a2
        return self.deflate(-a1, -a2)

    def intersection(self, o):
        x1, y1 = max(self.x, o.x), max(self.y, o.y)
        x2, y2 = min(self.r, o.r), min(self.b, o.b)
        if x2 <= x1 or y2 <= y1:
            return rect(0, 0, 0, 0)
        return rect(x1, y1, x2 - x1, y2 - y1)

    def intersects(self, o):
        return self.x < o.r and o.x < self.r and self.y < o.b and o.y < self.b

    def empty(self):
        return self.w <= 0 or self.h <= 0

    def offset(self, *args):
        dx, dy, _ = _xy(args)
        self.x += dx
        self.y += dy
        return self

    def contains(self, o):
        if isinstance(o, rect):
            return o.x >= self.x and o.y >= self.y and o.r <= self.r and o.b <= self.b
        return self.x <= o.x < self.r and self.y <= o.y < self.b

    def __eq__(self, o):
        return isinstance(o, rect) and (self.x, self.y, self.w, self.h) == (o.x, o.y, o.w, o.h)

    __hash__ = None

    def __iter__(self):
        yield from (self.x, self.y, self.w, self.h)

    def __repr__(self):
        return f"rect({self.x:f}, {self.y:f} -> {self.w:f} x {self.h:f})"


# ── mat3 ─────────────────────────────────────────────────────────────
class mat3:
    """2D affine transform [[a, c, e], [b, d, f], [0, 0, 1]].

    Chained ops post-multiply (``mat3().translate(t).rotate(d).scale(s)``
    scales first, then rotates, then translates) and mutate ``self``.
    """

    __slots__ = ("a", "b", "c", "d", "e", "f")

    def __init__(self):
        self.a, self.b, self.c, self.d, self.e, self.f = 1.0, 0.0, 0.0, 1.0, 0.0, 0.0

    def _post(self, a, b, c, d, e, f):
        sa, sb, sc, sd, se, sf = self.a, self.b, self.c, self.d, self.e, self.f
        self.a = sa * a + sc * b
        self.b = sb * a + sd * b
        self.c = sa * c + sc * d
        self.d = sb * c + sd * d
        self.e = sa * e + sc * f + se
        self.f = sb * e + sd * f + sf
        return self

    @staticmethod
    def trs(*args):
        tx, ty, i = _xy(args)
        degrees = args[i] if len(args) > i else 0
        scale = args[i + 1] if len(args) > i + 1 else 1.0
        return mat3().translate(tx, ty).rotate(degrees).scale(scale)

    def rotate(self, degrees):
        return self.rotate_radians(math.radians(degrees))

    def rotate_radians(self, radians):
        c, s = math.cos(radians), math.sin(radians)
        return self._post(c, s, -s, c, 0, 0)

    def translate(self, *args):
        x, y, _ = _xy(args)
        return self._post(1, 0, 0, 1, x, y)

    def scale(self, x, y=None):
        return self._post(x, 0, 0, x if y is None else y, 0, 0)

    def multiply(self, o):
        return self._post(o.a, o.b, o.c, o.d, o.e, o.f)

    def inverse(self):
        det = self.a * self.d - self.b * self.c
        m = mat3()
        if det == 0:
            return m
        m.a, m.b = self.d / det, -self.b / det
        m.c, m.d = -self.c / det, self.a / det
        m.e = -(m.a * self.e + m.c * self.f)
        m.f = -(m.b * self.e + m.d * self.f)
        return m

    def copy(self):
        m = mat3()
        m.a, m.b, m.c, m.d, m.e, m.f = self.a, self.b, self.c, self.d, self.e, self.f
        return m

    def __mul__(self, o):
        return self.copy().multiply(o)

    def apply(self, x, y):
        return self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f

    def scale_factor(self):
        """Approximate uniform scale (used to scale stroke widths)."""
        return math.sqrt(abs(self.a * self.d - self.b * self.c)) or 1.0

    def __repr__(self):
        return f"mat3({self.a:.3f}, {self.c:.3f}, {self.e:.3f} / {self.b:.3f}, {self.d:.3f}, {self.f:.3f})"


# ── color ────────────────────────────────────────────────────────────
def _clamp8(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _oklch_to_rgb(L, C, H):
    """L 0..1, C 0..~0.37, H degrees → (r, g, b) floats 0..1 (unclamped)."""
    hr = math.radians(H)
    a, b = C * math.cos(hr), C * math.sin(hr)
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l3, m3, s3 = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3
    g = -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3
    bl = -0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3
    return r, g, bl


def _rgb_to_oklch(r, g, b):
    """sRGB 0..255 → (L 0..1, C, H degrees)."""
    r, g, b = (_srgb_to_linear(v / 255) for v in (r, g, b))
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


_C_SCALE = 0.35 / 255  # oklch chroma counts → OKLab chroma


class color(int):
    """Immutable RGBA colour, packed as an int (0xRRGGBBAA).

    ``color.rgb/hsv/oklch`` construct one; every operation returns a new
    colour. Palette entries (``color.red`` ...) are attached at import
    (and re-tinted for Tufty by ``set_palette_variant``).
    """

    COMPLEMENT, SPLIT, TRIAD, TETRAD, SQUARE, ANALOGOUS = range(6)

    def __new__(cls, value=0, space="rgb", comps=None):
        obj = int.__new__(cls, int(value) & 0xFFFFFFFF)
        obj._space = space
        obj._comps = comps
        return obj

    # ── constructors ─────────────────────────────────────────────────
    @staticmethod
    def _pack(r, g, b, a=255, space="rgb", comps=None):
        r, g, b, a = _clamp8(r), _clamp8(g), _clamp8(b), _clamp8(a)
        return color((r << 24) | (g << 16) | (b << 8) | a, space,
                     comps if comps is not None else (r, g, b))

    @staticmethod
    def rgb(r, g=None, b=None, a=255):
        if g is None and b is None:  # v2-era greyscale shorthand
            g = b = r
        return color._pack(r, g, b, a)

    @staticmethod
    def hsv(h, s, v, a=255):
        # v3: 0-255 ints (hue wraps). v2-era apps passed 0..1 floats.
        if all(isinstance(x, float) and 0 <= x <= 1.0 for x in (h, s, v)):
            hf, sf, vf = h % 1.0, s, v
        else:
            hf = (h % 256) / 256
            sf = max(0, min(255, s)) / 255
            vf = max(0, min(255, v)) / 255
        r, g, b = colorsys.hsv_to_rgb(hf, sf, vf)
        return color._pack(r * 255, g * 255, b * 255, a, "hsv",
                           (int(hf * 256) % 256, int(sf * 255), int(vf * 255)))

    @staticmethod
    def oklch(l, c, h, a=255):  # noqa: E741
        r, g, b = _oklch_to_rgb(max(0, min(255, l)) / 255, max(0, c) * _C_SCALE,
                                (h % 256) * 360 / 256)
        return color._pack(_linear_to_srgb(r) * 255, _linear_to_srgb(g) * 255,
                           _linear_to_srgb(b) * 255, a, "oklch",
                           (int(l), int(c), int(h) % 256))

    # ── components ───────────────────────────────────────────────────
    r = property(lambda self: (int(self) >> 24) & 0xFF)
    g = property(lambda self: (int(self) >> 16) & 0xFF)
    b = property(lambda self: (int(self) >> 8) & 0xFF)
    a = property(lambda self: int(self) & 0xFF)

    def _hsv(self):
        h, s, v = colorsys.rgb_to_hsv(self.r / 255, self.g / 255, self.b / 255)
        return int(h * 256) % 256, int(s * 255), int(v * 255)

    def _lch(self):
        L, C, H = _rgb_to_oklch(self.r, self.g, self.b)
        return L * 255, C / _C_SCALE, H * 256 / 360

    h = property(lambda self: self._hsv()[0])
    s = property(lambda self: self._hsv()[1])
    v = property(lambda self: self._hsv()[2])
    l = property(lambda self: int(round(self._lch()[0])))  # noqa: E741
    c = property(lambda self: int(round(self._lch()[1])))

    @property
    def space(self):
        return getattr(self, "_space", "rgb")

    @property
    def p(self):
        return int(self)

    @property
    def luminance(self):
        r, g, b = (_srgb_to_linear(v / 255) for v in (self.r, self.g, self.b))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    @property
    def in_gamut(self):
        if self.space != "oklch" or not self._comps:
            return True
        l, c, h = self._comps  # noqa: E741
        rgb = _oklch_to_rgb(l / 255, c * _C_SCALE, h * 360 / 256)
        return all(-1e-4 <= _linear_to_srgb(v) <= 1 + 1e-4 and -1e-4 <= v <= 1 + 1e-4 for v in rgb)

    # ── conversions / maths ──────────────────────────────────────────
    def to_rgb(self):
        return color._pack(self.r, self.g, self.b, self.a)

    def to_oklch(self):
        L, C, H = self._lch()
        return color.oklch(round(L), round(C), round(H), self.a)

    def fit(self):
        return self.to_rgb()

    def contrast(self, other):
        a, b = self.luminance + 0.05, other.luminance + 0.05
        return max(a, b) / min(a, b)

    def difference(self, other):
        l1, c1, h1 = _rgb_to_oklch(self.r, self.g, self.b)
        l2, c2, h2 = _rgb_to_oklch(other.r, other.g, other.b)
        a1, b1 = c1 * math.cos(math.radians(h1)), c1 * math.sin(math.radians(h1))
        a2, b2 = c2 * math.cos(math.radians(h2)), c2 * math.sin(math.radians(h2))
        return math.sqrt((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2)

    @staticmethod
    def ramp(stops, count):
        stops = [(p, c) for p, c in stops] if stops and isinstance(stops[0], tuple) \
            else [(i / max(1, len(stops) - 1), c) for i, c in enumerate(stops)]
        out = []
        for i in range(count):
            t = i / max(1, count - 1)
            out.append(_sample_stops(stops, t))
        return out

    @staticmethod
    def max_chroma(l, h):  # noqa: E741
        lo, hi = 0, 255
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if color.oklch(l, mid, h).in_gamut:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def _with_lch(self, dl=0, dc=0, dh=0, scale=None):
        L, C, H = self._lch()
        if scale is not None:
            L *= scale
        return color.oklch(round(L + dl), max(0, round(C + dc)), round(H + dh) % 256, self.a)

    def rotate(self, counts):
        return self._with_lch(dh=counts)

    def saturate(self, amount):
        return self._with_lch(dc=amount)

    def harmony(self, scheme):
        offsets = {
            color.COMPLEMENT: (0, 128), color.SPLIT: (0, 107, 149),
            color.TRIAD: (0, 85, 171), color.TETRAD: (0, 43, 128, 171),
            color.SQUARE: (0, 64, 128, 192), color.ANALOGOUS: (-21, 0, 21),
        }.get(scheme, (0,))
        return tuple(self.rotate(o) for o in offsets)

    def tones(self, count):
        return tuple(self._with_lch(dl=(i - count // 2) * (200 / max(1, count))) for i in range(count))

    def readable_on(self, background, ratio=4.5):
        if self.contrast(background) >= ratio:
            return self
        for step in range(1, 256, 8):
            for cand in (self.lighten(step), self.darken(step)):
                if cand.contrast(background) >= ratio:
                    return cand
        return color.white if background.luminance < 0.5 else color.black

    def lighten(self, amount):
        return self._with_lch(dl=amount)

    def darken(self, amount):
        return self._with_lch(dl=-amount)

    def scale(self, percent):
        return self._with_lch(scale=percent / 100)

    def with_alpha(self, a):
        return color._pack(self.r, self.g, self.b, a, self.space, getattr(self, "_comps", None))

    def mix(self, other, t):
        k = max(0, min(255, t)) / 255
        return color._pack(
            self.r + (other.r - self.r) * k, self.g + (other.g - self.g) * k,
            self.b + (other.b - self.b) * k, self.a + (other.a - self.a) * k)

    def over(self, background):
        k = self.a / 255
        return color._pack(
            self.r * k + background.r * (1 - k), self.g * k + background.g * (1 - k),
            self.b * k + background.b * (1 - k), 255)

    def __add__(self, amount):
        return self.lighten(amount)

    def __sub__(self, amount):
        return self.darken(amount)

    def __mul__(self, factor):
        return self._with_lch(scale=factor)

    def __eq__(self, other):
        return isinstance(other, int) and int(self) == int(other)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return int.__hash__(self)

    def __repr__(self):
        comps = getattr(self, "_comps", None) or (self.r, self.g, self.b)
        return f"color.{self.space}({comps[0]}, {comps[1]}, {comps[2]}, {self.a})"


# name → (default rgba, tufty rgba or None) — from api/color.py PALETTE
_PALETTE = {
    "black": ((0x00, 0x00, 0x00, 0xFF), (0x14, 0x1E, 0x28, 0xFF)),
    "grape": ((0x44, 0x24, 0x34, 0xFF), None),
    "navy": ((0x30, 0x34, 0x6D, 0xFF), None),
    "grey": ((0x4E, 0x4A, 0x4E, 0xFF), None),
    "brown": ((0x85, 0x4C, 0x30, 0xFF), None),
    "green": ((0x34, 0x65, 0x24, 0xFF), None),
    "red": ((0xD0, 0x46, 0x48, 0xFF), None),
    "taupe": ((0x75, 0x71, 0x61, 0xFF), None),
    "blue": ((0x59, 0x7D, 0xCE, 0xFF), None),
    "orange": ((0xD2, 0x7D, 0x2C, 0xFF), None),
    "smoke": ((0x85, 0x95, 0xA1, 0xFF), None),
    "lime": ((0x6D, 0xAA, 0x2C, 0xFF), None),
    "latte": ((0xD2, 0xAA, 0x99, 0xFF), None),
    "cyan": ((0x6D, 0xC2, 0xCA, 0xFF), None),
    "yellow": ((0xDA, 0xD4, 0x5E, 0xFF), None),
    "white": ((0xFF, 0xFF, 0xFF, 0xFF), (0xDE, 0xEE, 0xD6, 0xFF)),
    "transparent": ((0x00, 0x00, 0x00, 0x00), None),
    "light_grey": ((0xC0, 0xC0, 0xC0, 0xFF), None),
    "dark_grey": ((0x40, 0x40, 0x40, 0xFF), None),
}
# v2-era names some apps still use
_ALIASES = {"gray": "grey", "light_gray": "light_grey", "dark_gray": "dark_grey"}


def set_palette_variant(tufty=False):
    """(Re)attach palette constants; Tufty uses tinted black/white."""
    for name, (rgba, tufty_rgba) in _PALETTE.items():
        setattr(color, name, color._pack(*(tufty_rgba if tufty and tufty_rgba else rgba)))
    for alias, name in _ALIASES.items():
        setattr(color, alias, getattr(color, name))
    # Non-palette extras used by some v2-era apps.
    color.magenta = color._pack(255, 0, 255)


set_palette_variant()


def _as_color(c):
    if isinstance(c, color):
        return c
    if isinstance(c, int):
        return color(c)
    return color.white


def _sample_stops(stops, t):
    """stops: [(pos, color)] sorted → colour at t (RGBA lerp)."""
    if not stops:
        return color.white
    if t <= stops[0][0]:
        return _as_color(stops[0][1])
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            k = 0 if p1 == p0 else (t - p0) / (p1 - p0)
            return _as_color(c0).mix(_as_color(c1), k * 255)
    return _as_color(stops[-1][1])


# ── palette ──────────────────────────────────────────────────────────
class palette:
    """Colour table for palettised images."""

    def __init__(self, colors):
        self._colors = [_as_color(c) for c in colors]

    def __len__(self):
        return len(self._colors)

    def __getitem__(self, i):
        return self._colors[i]

    def __setitem__(self, i, c):
        self._colors[i] = _as_color(c)

    @property
    def raw(self):
        return bytearray(b"".join(int(c).to_bytes(4, "big") for c in self._colors))


# ── brush ────────────────────────────────────────────────────────────
# 38 embedded 8x8 dither patterns (row bitmasks, MSB = leftmost pixel).
PATTERNS = [
    (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    (0x22, 0x00, 0x88, 0x00, 0x22, 0x00, 0x88, 0x00),
    (0x22, 0x88, 0x22, 0x88, 0x22, 0x88, 0x22, 0x88),
    (0x55, 0xAA, 0x55, 0xAA, 0x55, 0xAA, 0x55, 0xAA),
    (0xAA, 0x00, 0xAA, 0x00, 0xAA, 0x00, 0xAA, 0x00),
    (0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55),
    (0x11, 0x22, 0x44, 0x88, 0x11, 0x22, 0x44, 0x88),
    (0x77, 0x77, 0x77, 0x77, 0x77, 0x77, 0x77, 0x77),
    (0x4E, 0xCF, 0xFC, 0xE4, 0x27, 0x3F, 0xF3, 0x72),
    (0x7F, 0xEF, 0xFD, 0xDF, 0xFE, 0xF7, 0xBF, 0xFB),
    (0x00, 0x77, 0x77, 0x77, 0x00, 0x77, 0x77, 0x77),
    (0x00, 0x7F, 0x7F, 0x7F, 0x00, 0xF7, 0xF7, 0xF7),
    (0x7F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF),
    (0x7F, 0xBF, 0xDF, 0xFF, 0xFD, 0xFB, 0xF7, 0xFF),
    (0x7D, 0xBB, 0xC6, 0xBB, 0x7D, 0xFE, 0xFE, 0xFE),
    (0x07, 0x8B, 0xDD, 0xB8, 0x70, 0xE8, 0xDD, 0x8E),
    (0xAA, 0x5F, 0xBF, 0xBF, 0xAA, 0xF5, 0xFB, 0xFB),
    (0xDF, 0xAF, 0x77, 0x77, 0x77, 0x77, 0xFA, 0xFD),
    (0x40, 0xFF, 0x40, 0x40, 0x4F, 0x4F, 0x4F, 0x4F),
    (0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF),
    (0x7F, 0xFF, 0xF7, 0xFF, 0x7F, 0xFF, 0xF7, 0xFF),
    (0x77, 0xFF, 0xDD, 0xFF, 0x77, 0xFF, 0xDD, 0xFF),
    (0x77, 0xDD, 0x77, 0xDD, 0x77, 0xDD, 0x77, 0xDD),
    (0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF),
    (0x00, 0xFF, 0x00, 0xFF, 0x00, 0xFF, 0x00, 0xFF),
    (0xEE, 0xDD, 0xBB, 0x77, 0xEE, 0xDD, 0xBB, 0x77),
    (0x00, 0xFF, 0xFF, 0xFF, 0x00, 0xFF, 0xFF, 0xFF),
    (0xFE, 0xFD, 0xFB, 0xF7, 0xEF, 0xDF, 0xBF, 0x7F),
    (0x55, 0xFF, 0x7F, 0xFF, 0x77, 0xFF, 0x7F, 0xFF),
    (0x00, 0x7F, 0x7F, 0x7F, 0x7F, 0x7F, 0x7F, 0x7F),
    (0xF7, 0xE3, 0xDD, 0x3E, 0x7F, 0xFE, 0xFD, 0xFB),
    (0x77, 0xEB, 0xDD, 0xBE, 0x77, 0xFF, 0x55, 0xFF),
    (0xBF, 0x5F, 0xFF, 0xFF, 0xFB, 0xF5, 0xFF, 0xFF),
    (0xFC, 0x7B, 0xB7, 0xCF, 0xF3, 0xFD, 0xFE, 0xFE),
    (0x7F, 0x7F, 0xBE, 0xC1, 0xF7, 0xF7, 0xEB, 0x1C),
    (0xEF, 0xDF, 0xAB, 0x55, 0x00, 0xFD, 0xFB, 0xF7),
    (0x88, 0x76, 0x70, 0x70, 0x88, 0x67, 0x07, 0x07),
    (0xFF, 0xF7, 0xEB, 0xD5, 0xAA, 0xD5, 0xEB, 0xF7),
]


def _blend24(dst, rgba):
    """Alpha-blend packed RGBA over an rgb24 dst (-1 = transparent)."""
    a = rgba & 0xFF
    r, g, b = (rgba >> 24) & 0xFF, (rgba >> 16) & 0xFF, (rgba >> 8) & 0xFF
    if a >= 255 or dst < 0:
        return (r << 16) | (g << 8) | b if a > 0 else None
    if a == 0:
        return None
    k = a / 255
    dr, dg, db = (dst >> 16) & 0xFF, (dst >> 8) & 0xFF, dst & 0xFF
    return (int(r * k + dr * (1 - k)) << 16) | (int(g * k + dg * (1 - k)) << 8) | int(b * k + db * (1 - k))


def _adjust24(dst, fn):
    if dst < 0:
        return None
    r, g, b = fn((dst >> 16) & 0xFF, (dst >> 8) & 0xFF, dst & 0xFF)
    return (_clamp8(r) << 16) | (_clamp8(g) << 8) | _clamp8(b)


class _Brush:
    """A fill brush. ``kind`` selects behaviour; ``sampler(img)`` returns a
    per-pixel ``fn(x, y, dst_rgb24) -> rgb24 | None`` (None = leave dst)."""

    def __init__(self, kind, **params):
        self.kind = kind
        self.params = params

    # representative solid colour for primitives that can't sample
    def solid(self):
        p = self.params
        if self.kind == "pattern":
            return p["c1"]
        if self.kind == "gradient" and p["stops"]:
            return _as_color(p["stops"][0][1])
        return color.white

    def geometry(self, x1, y1, x2, y2, transform=None):
        if self.kind != "gradient":
            raise TypeError("geometry() requires a gradient brush")
        self.params.update(x1=x1, y1=y1, x2=x2, y2=y2, transform=transform)

    def ramp(self, stops):
        if self.kind != "fractal":
            raise TypeError("ramp() requires a fractal brush")
        self.params["stops"] = sorted(stops, key=lambda s: s[0])

    scale = property(lambda self: self.params.get("scale", 0.0))
    seed = property(lambda self: self.params.get("seed", 0))
    repeat = property(lambda self: self.params.get("repeat", 0))

    @property
    def transform(self):
        return self.params.get("transform")

    @transform.setter
    def transform(self, m):
        self.params["transform"] = m

    def sampler(self):  # noqa: C901 — one branch per brush kind
        p = self.params
        k = self.kind
        if k == "pattern":
            pat, c1, c2 = p["pattern"], int(p["c1"]), int(p["c2"])

            def fn(x, y, dst):
                return _blend24(dst, c1 if pat[y & 7] & (0x80 >> (x & 7)) else c2)
            return fn
        if k == "gradient":
            stops = p["stops"]
            inv = p["transform"].inverse() if p.get("transform") else None
            x1, y1, x2, y2 = p["x1"], p["y1"], p["x2"], p["y2"]
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy or 1.0
            radius = math.sqrt(L2)
            a0 = math.atan2(dy, dx)
            gtype = p["type"]
            lut = [int(_sample_stops(stops, i / 255)) for i in range(256)]

            def fn(x, y, dst):
                px, py = (x + 0.5, y + 0.5) if inv is None else inv.apply(x + 0.5, y + 0.5)
                if gtype == brush.RADIAL:
                    t = math.hypot(px - x1, py - y1) / radius
                elif gtype == brush.CONICAL:
                    t = ((math.atan2(py - y1, px - x1) - a0) / (2 * math.pi)) % 1.0
                else:
                    t = ((px - x1) * dx + (py - y1) * dy) / L2
                t = 0 if t < 0 else 1 if t > 1 else t
                return _blend24(dst, lut[int(t * 255)])
            return fn
        if k == "image":
            src = p["img"]
            inv = p["transform"].inverse() if p.get("transform") else None
            sw, sh = src.width, src.height

            def fn(x, y, dst):
                sx, sy = (x, y) if inv is None else inv.apply(x + 0.5, y + 0.5)
                sx, sy = int(math.floor(sx)) % max(1, sw), int(math.floor(sy)) % max(1, sh)
                v = src._get24(sx, sy)
                if v >= 0:
                    return v
                if v == -1:
                    return None
                p = -2 - v  # partially transparent texel (see badgeware_tufty._enc)
                return _blend24(dst, ((p & 0xFFFFFF) << 8) | ((p >> 24) & 0xFF))
            return fn
        if k == "fractal":
            stops = p.get("stops") or [(0.0, color.black), (1.0, color.white)]
            sc = p["scale"] or 64.0
            seed = p["seed"]

            def fn(x, y, dst):
                n = 0.5 + 0.25 * math.sin((x + seed) / sc * 2.1) + 0.25 * math.cos((y - seed) / sc * 1.7)
                return _blend24(dst, int(_sample_stops(stops, n)))
            return fn
        if k == "erase":
            c = p.get("c")
            if c is None:
                return lambda x, y, dst: -1
            return lambda x, y, dst: _blend24(dst, int(c))
        if k == "lighten":
            amt = p["amount"]
            return lambda x, y, dst: _adjust24(dst, lambda r, g, b: (r + amt, g + amt, b + amt))
        if k == "darken":
            amt = p["amount"]
            return lambda x, y, dst: _adjust24(dst, lambda r, g, b: (r - amt, g - amt, b - amt))
        if k == "monochrome":
            return lambda x, y, dst: _adjust24(dst, lambda r, g, b: ((r * 3 + g * 6 + b) // 10,) * 3)
        if k == "invert":
            return lambda x, y, dst: _adjust24(dst, lambda r, g, b: (255 - r, 255 - g, 255 - b))
        if k == "threshold":
            lvl, lo, hi = p["level"], int(p["lo"]), int(p["hi"])
            return lambda x, y, dst: None if dst < 0 else _blend24(
                dst, hi if ((dst >> 16 & 255) * 3 + (dst >> 8 & 255) * 6 + (dst & 255)) // 10 >= lvl else lo)
        if k == "duotone":
            sh_, hi_ = _as_color(p["shadow"]), _as_color(p["highlight"])
            return lambda x, y, dst: None if dst < 0 else _blend24(
                dst, int(sh_.mix(hi_, ((dst >> 16 & 255) * 3 + (dst >> 8 & 255) * 6 + (dst & 255)) // 10)))
        # pixelate / blur / dither / noise / glitch / crt / ... : approximated
        # as a no-op over the destination (the shape still "masks" correctly).
        return lambda x, y, dst: None


class brush:
    """Brush factory (``brush.pattern(...)``, ``brush.gradient(...)`` ...)."""

    LINEAR, RADIAL, CONICAL = 0, 1, 2

    @staticmethod
    def pattern(c1, c2, p):
        pat = tuple(p) if isinstance(p, (tuple, list)) else PATTERNS[max(0, min(37, int(p)))]
        return _Brush("pattern", c1=_as_color(c1), c2=_as_color(c2), pattern=pat)

    @staticmethod
    def image(img, transform=None, filter=0):  # noqa: A002
        if isinstance(transform, int) and not isinstance(transform, mat3):
            transform, filter = None, transform
        return _Brush("image", img=img, transform=transform, filter=filter)

    @staticmethod
    def gradient(*args, **kw):
        # v2-era: gradient(start_color, end_color[, direction])
        if len(args) >= 2 and isinstance(args[0], color) and isinstance(args[1], color):
            return _Brush("gradient", type=brush.LINEAR, x1=0, y1=0, x2=0, y2=1,
                          stops=[(0.0, args[0]), (1.0, args[1])], transform=None)
        gtype, x1, y1, x2, y2 = args[:5]
        stops = args[5] if len(args) > 5 else kw.get("stops", [])
        transform = args[6] if len(args) > 6 else kw.get("transform")
        stops = sorted(((float(pos), _as_color(c)) for pos, c in stops), key=lambda s: s[0])
        return _Brush("gradient", type=gtype, x1=x1, y1=y1, x2=x2, y2=y2,
                      stops=stops, transform=transform)

    @staticmethod
    def fractal(scale=64.0, octaves=3, persistence=0.4, repeat=0, seed=0, transform=None):
        return _Brush("fractal", scale=scale, octaves=octaves, persistence=persistence,
                      repeat=repeat, seed=seed, transform=transform, stops=None)

    @staticmethod
    def erase(c=None):
        return _Brush("erase", c=None if c is None else _as_color(c))

    @staticmethod
    def solid(c):  # v2-era helper
        return _as_color(c)


def _filter_brush(kind, *names):
    def make(*args):
        trace_log("badgeware", f"brush.{kind}{args}")
        return _Brush(kind, **dict(zip(names, args)))
    make.__name__ = kind
    return staticmethod(make)


for _kind, _names in {
    "pixelate": ("size",), "blur": ("radius",), "lighten": ("amount",),
    "darken": ("amount",), "monochrome": (), "dither": (),
    "palette_dither": ("palette", "strength"), "invert": (),
    "threshold": ("level", "lo", "hi"), "saturation": ("amount",),
    "contrast": ("amount",), "duotone": ("shadow", "highlight"),
    "crt": ("spacing", "darkness"), "grid": ("spacing", "darkness"),
    "vignette": ("strength",), "noise": ("amount", "interval"),
    "glitch": ("amount",), "oilpaint": ("radius", "strength"),
    "phosphor": ("tint",), "nightvision": (), "chromatic": ("offset",),
}.items():
    setattr(brush, _kind, _filter_brush(_kind, *_names))


# ── tween ────────────────────────────────────────────────────────────
def _bounce_out(t):
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def _make_easings():
    c1 = 1.70158
    c3 = c1 + 1
    c4 = (2 * math.pi) / 3

    def inout(fin):
        return lambda t: fin(2 * t) / 2 if t < 0.5 else 1 - fin(2 - 2 * t) / 2

    def out(fin):
        return lambda t: 1 - fin(1 - t)

    ins = {
        "QUAD": lambda t: t ** 2, "CUBIC": lambda t: t ** 3,
        "QUART": lambda t: t ** 4, "QUINT": lambda t: t ** 5,
        "SINE": lambda t: 1 - math.cos(t * math.pi / 2),
        "EXPO": lambda t: 0 if t == 0 else 2 ** (10 * t - 10),
        "CIRC": lambda t: 1 - math.sqrt(max(0.0, 1 - t * t)),
        "BACK": lambda t: c3 * t ** 3 - c1 * t ** 2,
        "ELASTIC": lambda t: t if t in (0, 1) else -(2 ** (10 * t - 10)) * math.sin((t * 10 - 10.75) * c4),
        "BOUNCE": lambda t: 1 - _bounce_out(1 - t),
    }
    table = [lambda t: t]
    names = ["LINEAR"]
    for fam, fin in ins.items():
        table += [fin, out(fin), inout(fin)]
        names += [f"{fam}_IN", f"{fam}_OUT", f"{fam}_INOUT"]
    return names, table


_EASE_NAMES, _EASES = _make_easings()


def _ticks_ms():
    import time as _t
    return _t.monotonic() * 1000


class tween:
    """Interpolate between two endpoints (numbers, vec2s or colours)."""

    def __init__(self, start, end, duration=1.0, easing=0):
        self._from, self._to = start, end
        self._duration = duration
        self._easing = _EASES[easing] if 0 <= easing < len(_EASES) else _EASES[0]
        self._t0 = None
        self._stopped = None

    def _lerp(self, k):
        a, b = self._from, self._to
        if isinstance(a, color) and isinstance(b, color):
            return a.mix(b, k * 255)
        if isinstance(a, vec2):
            return a.lerp(b, k)
        v = a + (b - a) * k
        return v

    def at(self, t):
        k = 0.0 if not self._duration else max(0.0, min(1.0, t / self._duration))
        return self._lerp(self._easing(k))

    def start(self, t=None):
        if t is None and self._t0 is not None and self._stopped is None:
            return  # already running: start() is idempotent per frame
        self._t0 = _ticks_ms() if t is None else t
        self._stopped = None

    def stop(self):
        self._stopped = self.elapsed

    from_ = property(lambda self: self._from)
    to = property(lambda self: self._to)
    duration = property(lambda self: self._duration)

    @property
    def elapsed(self):
        if self._t0 is None:
            return 0
        if self._stopped is not None:
            return self._stopped
        return _ticks_ms() - self._t0

    @property
    def now(self):
        return self.at(self.elapsed)

    @property
    def done(self):
        return self._t0 is not None and self.elapsed >= self._duration

    @property
    def running(self):
        return self._t0 is not None and self._stopped is None


for _i, _n in enumerate(_EASE_NAMES):
    setattr(tween, _n, _i)


# ── algorithm ────────────────────────────────────────────────────────
class algorithm:
    """Geometry helpers."""

    @staticmethod
    def clip_line(p1, p2, bounds):
        """Liang–Barsky clip of p1→p2 to bounds, updating in place."""
        x0, y0, x1, y1 = p1.x, p1.y, p2.x, p2.y
        dx, dy = x1 - x0, y1 - y0
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x0 - bounds.x), (dx, bounds.x + bounds.w - x0),
                     (-dy, y0 - bounds.y), (dy, bounds.y + bounds.h - y0)):
            if p == 0:
                if q < 0:
                    return False
                continue
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
        p1.x, p1.y = x0 + t0 * dx, y0 + t0 * dy
        p2.x, p2.y = x0 + t1 * dx, y0 + t1 * dy
        return True

    @staticmethod
    def dda(origin, angle, depth):
        """Grid traversal from origin along angle (radians); returns
        (point, cell, edge, offset, distance) for each cell edge crossed."""
        dx, dy = math.cos(angle), math.sin(angle)
        x, y = origin.x, origin.y
        cx, cy = math.floor(x), math.floor(y)
        step_x, step_y = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
        tdx = abs(1 / dx) if dx else math.inf
        tdy = abs(1 / dy) if dy else math.inf
        tx = ((cx + 1 - x) if dx > 0 else (x - cx)) * tdx
        ty = ((cy + 1 - y) if dy > 0 else (y - cy)) * tdy
        hits = []
        while True:
            if tx < ty:
                dist, tx = tx, tx + tdx
                cx += step_x
                edge = 0 if step_x > 0 else 2
            else:
                dist, ty = ty, ty + tdy
                cy += step_y
                edge = 1 if step_y > 0 else 3
            if dist > depth:
                break
            pt = vec2(x + dx * dist, y + dy * dist)
            off = (pt.y - math.floor(pt.y)) if edge in (0, 2) else (pt.x - math.floor(pt.x))
            hits.append((pt, vec2(cx, cy), edge, off, dist))
        return hits

    @staticmethod
    def raycast(origin, angle, fov, rays, max_dist, map, width, height, screen_width):  # noqa: A002
        """Cast `rays` rays across a `fov` (radians) projection centred on
        `angle`. Each hit on a non-zero tile is recorded as
        (tile, point, cell, edge, offset, perp_distance, ray_angle); tiles
        >= 128 are opaque and end the ray, lower ones let it continue."""
        out = []
        d_proj = (screen_width * 0.5) / math.tan(fov * 0.5)
        for i in range(rays):
            sx = (i + 0.5) * (screen_width / rays) - screen_width * 0.5
            a = angle + math.atan(sx / d_proj)
            ray_hits = []
            for pt, cell, edge, off, dist in algorithm.dda(origin, a, max_dist):
                cx, cy = int(cell.x), int(cell.y)
                if not (0 <= cx < width and 0 <= cy < height):
                    break
                tile = map[cy * width + cx]
                if tile:
                    ray_hits.append((tile, pt, cell, edge, off, dist * math.cos(a - angle), a))
                    if tile >= 128:
                        break
            out.append(ray_hits)
        return tuple(out)
