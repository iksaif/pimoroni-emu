"""Vectorised pixel pipeline for the badgeware mock (numpy).

Images are ``(H, W, 4)`` uint8 arrays of straight-alpha RGBA — the same
byte order PicoVector uses in memory (``uint32`` with red in the low
byte), so raw-buffer code (``memoryview(img)``, viper ``ptr32``) sees the
layout it would on a device.

Every brush is evaluated once per drawing call over the call's bounding
box (``render_brush``) and the shape's spans then copy from that result:

* *source* brushes (colours, patterns, gradients, image, fractal) produce
  an RGBA layer composited **over** the destination;
* *filter* brushes (blur, pixelate, invert, crt, ...) compute replacement
  pixels **from** the destination (whole image, so neighbourhood filters
  read outside the shape like upstream does).

The algorithms follow the upstream brushes/filters in
vendor/picovector-micropython/picovector/{brushes,filters}/ — reimplemented
here, not copied.
"""

from __future__ import annotations

import math
import time

import numpy as np

_T0 = time.monotonic()


def ticks():
    """Milliseconds since start (PV_TICKS)."""
    return int((time.monotonic() - _T0) * 1000)


# ── helpers ──────────────────────────────────────────────────────────
def lum(a):
    """Integer luminance (77r + 150g + 29b) >> 8, as int32."""
    a = a.astype(np.int32, copy=False)
    return (77 * a[..., 0] + 150 * a[..., 1] + 29 * a[..., 2]) >> 8


def c8(a):
    return np.clip(a, 0, 255).astype(np.uint8)


def rgba_of(c):
    """Packed 0xRRGGBBAA colour int → (r, g, b, a)."""
    c = int(c)
    return ((c >> 24) & 255, (c >> 16) & 255, (c >> 8) & 255, c & 255)


def over(dst, src):
    """Straight-alpha `src` over `dst` (both (h, w, 4) uint8)."""
    sa = src[..., 3:4].astype(np.float32) / 255.0
    if not sa.any():
        return dst.copy()
    da = dst[..., 3:4].astype(np.float32) / 255.0
    oa = sa + da * (1.0 - sa)
    rgb = (src[..., :3] * sa + dst[..., :3] * da * (1.0 - sa)) / np.maximum(oa, 1e-6)
    out = np.empty_like(dst)
    out[..., :3] = c8(np.rint(rgb))
    out[..., 3:4] = c8(np.rint(oa * 255.0))
    return out


def lerp(dst, src, k):
    """dst + (src - dst) * k for k in [0, 1] (all four channels)."""
    if k >= 1:
        return src
    if k <= 0:
        return dst
    return c8(np.rint(dst.astype(np.float32) + (src.astype(np.float32) - dst) * k))


def keep_alpha(dst, rgb):
    out = dst.copy()
    out[..., :3] = rgb
    return out


def _hash32(*terms):
    h = np.zeros(np.broadcast(*terms).shape, dtype=np.uint32)
    for t in terms:
        h ^= t
    h ^= h >> np.uint32(13)
    h *= np.uint32(0x5BD1E995)
    h ^= h >> np.uint32(15)
    return h


def _coords(x0, y0, w, h):
    xs = np.arange(x0, x0 + w, dtype=np.int64)
    ys = np.arange(y0, y0 + h, dtype=np.int64)
    return np.meshgrid(xs, ys)


def box_blur(arr, r):
    """Box average over a (2r+1)^2 window with edge clamping."""
    r = int(r)
    if r < 1:
        return arr.copy()
    a = arr.astype(np.int32)
    for axis in (0, 1):
        n = a.shape[axis]
        pad = [(0, 0)] * 3
        pad[axis] = (r + 1, r)
        p = np.pad(a, pad, mode="edge")
        cs = np.cumsum(p, axis=axis)
        hi = np.take(cs, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
        lo = np.take(cs, np.arange(0, n), axis=axis)
        a = (hi - lo) // (2 * r + 1)
    return a.astype(np.uint8)


def gaussian(arr, radius):
    """Gaussian-ish blur via Pillow (C), all four channels."""
    from PIL import Image, ImageFilter
    if radius <= 0:
        return arr.copy()
    im = Image.fromarray(np.ascontiguousarray(arr), "RGBA")
    return np.asarray(im.filter(ImageFilter.GaussianBlur(radius)), dtype=np.uint8).copy()


# ── palettes ─────────────────────────────────────────────────────────
_BAYER4 = np.array([0, 136, 34, 170, 204, 68, 238, 102, 51, 187, 17, 153, 255, 119, 221, 85],
                   dtype=np.int32).reshape(4, 4)
_DITHER_HI = np.array([64, 191, 191, 255], dtype=np.int32)
_DITHER_LO = np.array([0, 64, 64, 191], dtype=np.int32)
_BAYER8 = np.array([
    0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26,
    12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22,
    3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25,
    15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21,
], dtype=np.int32).reshape(8, 8)


def _palette_rgba(colors):
    out = []
    for c in colors:
        if isinstance(c, (tuple, list)):
            r, g, b = c[:3]
            out.append((r, g, b, c[3] if len(c) > 3 else 255))
        else:
            out.append(rgba_of(c))
    return np.array(out, dtype=np.uint8)


_PD_CACHE: dict = {}


def palette_dither(arr, xs, ys, colors, strength=64):
    pal = _palette_rgba(colors)
    key = (pal.tobytes(), int(strength))
    cached = _PD_CACHE.get(key)
    if cached is None:
        p = pal[:, :3].astype(np.int64)
        n = len(p)
        spread = 0
        if n > 1:
            d = ((p[:, None, :] - p[None, :, :]) ** 2).sum(-1).astype(np.float64)
            np.fill_diagonal(d, np.inf)
            spread = int(np.sqrt(d.min(1)).astype(np.int64).sum() // n) * int(strength) // 128
        centres = (np.arange(16) << 4) | 8
        cube = np.stack(np.meshgrid(centres, centres, centres, indexing="ij"), -1).reshape(-1, 3)
        idx = ((cube[:, None, :] - p[None, :, :]) ** 2).sum(-1).argmin(1)
        cached = (spread, idx.astype(np.int32))
        _PD_CACHE[key] = cached
    spread, cube_idx = cached
    bias = ((_BAYER8[ys & 7, xs & 7] - 32) * spread) >> 6
    a = arr.astype(np.int32)
    r = np.clip(a[..., 0] + bias, 0, 255) >> 4
    g = np.clip(a[..., 1] + bias, 0, 255) >> 4
    b = np.clip(a[..., 2] + bias, 0, 255) >> 4
    return pal[cube_idx[(r << 8) | (g << 4) | b]]


# ── per-kind brush renderers ─────────────────────────────────────────
def _tube(xs, ys, W, H):
    dx = np.abs(2 * xs - W)
    dy = np.abs(2 * ys - H)
    nx = (dx * 255 // max(1, W)) if W else 0 * dx
    ny = (dy * 255 // max(1, H)) if H else 0 * dy
    corner = (nx * nx + ny * ny) >> 8
    f = np.where(corner <= 210, 255, 255 - (corner - 210))
    return np.maximum(f, 40)


def _scale_rgb(dst, f):
    return keep_alpha(dst, c8((dst[..., :3].astype(np.int32) * f[..., None]) >> 8))


def _filter(kind, p, full, x0, y0, w, h):
    """Compute replacement pixels for a filter brush over region
    [x0:x0+w, y0:y0+h] of `full` (the whole target, (H, W, 4))."""
    H, W = full.shape[:2]
    dst = full[y0:y0 + h, x0:x0 + w]
    xs, ys = _coords(x0, y0, w, h)
    a32 = dst.astype(np.int32)
    if kind in ("lighten", "darken"):
        amt = int(p.get("amount", 0)) * (1 if kind == "lighten" else -1)
        return keep_alpha(dst, c8(a32[..., :3] + amt))
    if kind == "monochrome":
        lu = lum(dst).astype(np.uint8)
        return keep_alpha(dst, np.repeat(lu[..., None], 3, -1))
    if kind == "invert":
        return keep_alpha(dst, 255 - dst[..., :3])
    if kind == "threshold":
        lo, hi = np.array(rgba_of(p["lo"]), np.uint8), np.array(rgba_of(p["hi"]), np.uint8)
        return np.where((lum(dst) > int(p["level"]))[..., None], hi, lo).astype(np.uint8)
    if kind in ("saturation", "contrast"):
        amt = int(p.get("amount", 0))
        factor = 0 if amt < -256 else 256 + amt
        if kind == "saturation":
            lu = lum(dst)[..., None]
            return keep_alpha(dst, c8(lu + (((a32[..., :3] - lu) * factor) >> 8)))
        return keep_alpha(dst, c8(128 + (((a32[..., :3] - 128) * factor) >> 8)))
    if kind == "duotone":
        s = np.array(rgba_of(p["shadow"]), np.int32)
        hi = np.array(rgba_of(p["highlight"]), np.int32)
        lut = (s[None, :] + (hi - s)[None, :] * np.arange(256)[:, None] // 255).astype(np.uint8)
        return lut[lum(dst)]
    if kind == "crt":
        spacing = max(1, int(p.get("spacing", 2)))
        sl = 255 - int(p.get("darkness", 0))
        st = max(0, min(256, int(p.get("strength", 256))))
        line = np.where(ys % spacing == 0, sl, 255)
        f = line * _tube(xs, ys, W, H) // 255
        f = 255 - (((255 - f) * st) >> 8)
        return _scale_rgb(dst, f)
    if kind == "grid":
        spacing = max(1, int(p.get("spacing", 2)))
        f = np.where((ys % spacing == 0) | (xs % spacing == 0), 255 - int(p.get("darkness", 0)), 256)
        return _scale_rgb(dst, f)
    if kind == "vignette":
        cx, cy = W // 2, H // 2
        maxd2 = max(1, cx * cx + cy * cy)
        dark = np.minimum(255, int(p.get("strength", 0)) * ((xs - cx) ** 2 + (ys - cy) ** 2) // maxd2)
        return _scale_rgb(dst, 255 - dark)
    if kind == "noise":
        amount = int(p.get("amount", 0))
        interval = int(p.get("interval", 0) or 0)
        frame = ticks() // interval if interval > 0 else 0
        hsh = _hash32(xs.astype(np.uint32) * np.uint32(73856093), ys.astype(np.uint32) * np.uint32(19349663),
                      np.uint32((frame * 83492791) & 0xFFFFFFFF))
        d = (hsh % np.uint32(max(1, 2 * amount + 1))).astype(np.int32) - amount
        return keep_alpha(dst, c8(a32[..., :3] + d[..., None]))
    if kind == "nightvision":
        frame = ticks() // 50
        lu = lum(dst)
        g = np.minimum(255, lu * 2)
        r = b = lu // 4
        hsh = _hash32(xs.astype(np.uint32) * np.uint32(73856093), ys.astype(np.uint32) * np.uint32(19349663),
                      np.uint32((frame * 83492791) & 0xFFFFFFFF))
        d = (hsh % np.uint32(41)).astype(np.int32) - 20
        cx, cy = W // 2, H // 2
        maxd2 = max(1, cx * cx + cy * cy)
        f = 255 - np.minimum(200, 200 * ((xs - cx) ** 2 + (ys - cy) ** 2) // maxd2)
        rgb = np.stack([np.clip(r + d, 0, 255), np.clip(g + d, 0, 255), np.clip(b + d, 0, 255)], -1)
        return keep_alpha(dst, c8((rgb * f[..., None]) >> 8))
    if kind == "phosphor":
        t = np.array(rgba_of(p["tint"])[:3], np.int32)
        lu = np.clip(128 + (lum(dst) - 128) * 3 // 2, 0, 255)
        return keep_alpha(dst, c8(t[None, None, :] * lu[..., None] // 255))
    if kind == "dither":
        lu = lum(dst)
        scale = _BAYER4[ys & 3, xs & 3]
        hi, lo = _DITHER_HI[lu >> 6], _DITHER_LO[lu >> 6]
        v = np.where(lu > lo + (((hi - lo) * scale) >> 8), hi, lo).astype(np.uint8)
        return keep_alpha(dst, np.repeat(v[..., None], 3, -1))
    if kind == "palette_dither":
        return palette_dither(dst, xs, ys, p.get("palette") or [], p.get("strength", 64))
    if kind == "pixelate":
        s = max(1, int(p.get("size", 1)))
        return full[np.clip(ys // s * s, 0, H - 1), np.clip(xs // s * s, 0, W - 1)]
    if kind == "blur":
        r = max(1, min(32, int(p.get("radius", 1))))
        y_lo, y_hi = max(0, y0 - r), min(H, y0 + h + r)
        x_lo, x_hi = max(0, x0 - r), min(W, x0 + w + r)
        blurred = box_blur(full[y_lo:y_hi, x_lo:x_hi], r)
        return blurred[y0 - y_lo:y0 - y_lo + h, x0 - x_lo:x0 - x_lo + w]
    if kind == "chromatic":
        off = int(p.get("offset", 0))
        out = dst.copy()
        out[..., 0] = full[ys, np.clip(xs - off, 0, W - 1), 0]
        out[..., 2] = full[ys, np.clip(xs + off, 0, W - 1), 2]
        return out
    if kind == "glitch":
        return _glitch(full, x0, y0, w, h, int(p.get("amount", 0)))
    if kind == "oilpaint":
        return _oilpaint(full, x0, y0, w, h, int(p.get("radius", 1)), int(p.get("strength", 255)))
    return dst.copy()


def _h32(a):
    a &= 0xFFFFFFFF
    a ^= a >> 16
    a = (a * 0x7FEB352D) & 0xFFFFFFFF
    a ^= a >> 15
    a = (a * 0x846CA68B) & 0xFFFFFFFF
    a ^= a >> 16
    return a


def _glitch(full, x0, y0, w, h, amount):
    H, W = full.shape[:2]
    tf = ticks() // 80
    out = full[y0:y0 + h, x0:x0 + w].copy()
    xs = np.arange(x0, x0 + w)
    for j in range(h):
        y = y0 + j
        hl = _h32(((y * 2246822519) ^ (tf * 3266489917)) & 0xFFFFFFFF)
        if (hl & 0x3FF) < (amount >> 1):
            col = np.array((0, 255, 255) if hl & 0x400 else (255, 0, 255), np.int32)
            row = out[j, :, :3].astype(np.int32)
            out[j, :, :3] = c8(row + (((col - row) * 128) >> 8))
            continue
        hb = _h32((((y >> 3) * 2654435761) ^ (tf * 40503)) & 0xFFFFFFFF)
        if (hb & 0xFF) < amount:
            shift = (((hb >> 8) & 0x7F) - 64) * amount // 512
            ca = 1 + ((hb >> 16) & 3)
            sx = xs + shift
            out[j, :, 0] = full[y, np.clip(sx - ca, 0, W - 1), 0]
            out[j, :, 1] = full[y, np.clip(sx, 0, W - 1), 1]
            out[j, :, 2] = full[y, np.clip(sx + ca, 0, W - 1), 2]
            out[j, :, 3] = full[y, np.clip(sx, 0, W - 1), 3]
    return out


def _oilpaint(full, x0, y0, w, h, radius, strength):
    H, W = full.shape[:2]
    radius = max(1, min(4, radius))
    strength = max(0, min(255, strength))
    step = 2 if radius >= 3 else 1
    xs, ys = _coords(x0, y0, w, h)
    cnt = np.zeros((8, h, w), np.int32)
    sums = np.zeros((8, h, w, 3), np.int64)
    flat_lum = lum(full)
    for dy in range(-radius, radius + 1, step):
        yy = np.clip(ys + dy, 0, H - 1)
        for dx in range(-radius, radius + 1, step):
            xx = np.clip(xs + dx, 0, W - 1)
            q = full[yy, xx, :3].astype(np.int64)
            bkt = flat_lum[yy, xx] >> 5
            for b in range(8):
                m = bkt == b
                cnt[b] += m
                sums[b] += q * m[..., None]
    best = cnt.argmax(0)
    sel = np.take_along_axis(sums, best[None, ..., None], 0)[0]
    n = np.take_along_axis(cnt, best[None], 0)[0][..., None]
    o = sel // np.maximum(n, 1)
    c = full[y0:y0 + h, x0:x0 + w].astype(np.int64)
    rgb = c[..., :3] + (((o - c[..., :3]) * strength) >> 8)
    return keep_alpha(full[y0:y0 + h, x0:x0 + w], c8(rgb))


# ── source brushes ───────────────────────────────────────────────────
def _stops_lut(stops):
    """[(pos, color), ...] → (256, 4) uint8 RGBA lerp table."""
    lut = np.zeros((256, 4), np.float32)
    if not stops:
        lut[:] = 255
        return lut.astype(np.uint8)
    pos = np.array([float(s[0]) for s in stops], np.float32)
    cols = np.array([rgba_of(s[1]) for s in stops], np.float32)
    t = np.linspace(0, 1, 256, dtype=np.float32)
    for ch in range(4):
        lut[:, ch] = np.interp(t, pos, cols[:, ch])
    return c8(np.rint(lut))


def _inv_coords(transform, xs, ys):
    px, py = xs + 0.5, ys + 0.5
    if transform is None:
        return px, py
    inv = transform.inverse()
    return inv.a * px + inv.c * py + inv.e, inv.b * px + inv.d * py + inv.f


def _source(kind, p, x0, y0, w, h):
    xs, ys = _coords(x0, y0, w, h)
    if kind == "pattern":
        pat = np.array(p["pattern"], np.int32)
        bits = (pat[ys & 7] >> (7 - (xs & 7))) & 1
        c1 = np.array(rgba_of(p["c1"]), np.uint8)
        c2 = np.array(rgba_of(p["c2"]), np.uint8)
        return np.where(bits[..., None].astype(bool), c1, c2).astype(np.uint8)
    if kind == "gradient":
        lut = _stops_lut(p["stops"])
        px, py = _inv_coords(p.get("transform"), xs, ys)
        x1, y1, x2, y2 = (float(p[k]) for k in ("x1", "y1", "x2", "y2"))
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        gtype = p["type"]
        if gtype == 1:  # RADIAL
            t = np.hypot(px - x1, py - y1) / math.sqrt(L2)
        elif gtype == 2:  # CONICAL (fraction of a turn, clockwise from p1→p2)
            t = ((np.arctan2(py - y1, px - x1) - math.atan2(dy, dx)) / (2 * math.pi)) % 1.0
        else:
            t = ((px - x1) * dx + (py - y1) * dy) / L2
        return lut[np.clip((t * 255).astype(np.int32), 0, 255)]
    if kind == "image":
        src = p["img"]._arr
        sh, sw = src.shape[:2]
        if sw == 0 or sh == 0:
            return np.zeros((h, w, 4), np.uint8)
        if p.get("transform") is None:
            sx, sy = xs, ys
        else:
            fx, fy = _inv_coords(p["transform"], xs, ys)
            sx, sy = np.floor(fx).astype(np.int64), np.floor(fy).astype(np.int64)
        return src[sy % sh, sx % sw]
    if kind == "fractal":
        return _fractal(p, xs, ys)
    return np.zeros((h, w, 4), np.uint8)


def _fractal(p, xs, ys):
    seed = int(p.get("seed", 0))
    octaves = max(1, min(4, int(p.get("octaves", 3))))
    persistence = max(0.05, min(0.95, float(p.get("persistence", 0.4))))
    cell = max(0.01, float(p.get("scale", 64.0)))
    limit = 256 >> (octaves - 1)
    rep = int(p.get("repeat", 0) or 0)
    wanted = rep if 0 < rep < limit else limit
    period = 1
    while period * 2 <= wanted:
        period *= 2
    rng = np.random.default_rng(seed)
    perm = rng.permutation(256).astype(np.int64)
    weights = np.array([persistence ** o for o in range(octaves)])
    weights = weights / weights.sum()
    fx, fy = _inv_coords(p.get("transform"), xs, ys)
    fx, fy = fx / cell, fy / cell
    field = np.zeros(xs.shape, np.float64)
    for o in range(octaves):
        wrap = (period << o) - 1
        gx, gy = fx * (1 << o), fy * (1 << o)
        ix, iy = np.floor(gx).astype(np.int64), np.floor(gy).astype(np.int64)
        tx, ty = gx - ix, gy - iy
        tx = tx * tx * tx * (tx * (tx * 6 - 15) + 10)
        ty = ty * ty * ty * (ty * (ty * 6 - 15) + 10)

        def val(cx, cy, wrap=wrap):
            return perm[(perm[cx & wrap & 255] + (cy & wrap)) & 255] / 255.0

        v00, v10 = val(ix, iy), val(ix + 1, iy)
        v01, v11 = val(ix, iy + 1), val(ix + 1, iy + 1)
        top = v00 + (v10 - v00) * tx
        bot = v01 + (v11 - v01) * tx
        field += (top + (bot - top) * ty) * weights[o]
    # ramp positions are area fractions of the field: map through its CDF
    sample = np.sort(field.ravel())
    if sample.size > 1 and sample[-1] > sample[0]:
        t = np.searchsorted(sample, field) / (sample.size - 1)
    else:
        t = field
    lut = _stops_lut(p.get("stops") or [(0.0, 0x000000FF), (1.0, 0xFFFFFFFF)])
    return lut[np.clip((t * 255).astype(np.int32), 0, 255)]


SOURCE_KINDS = frozenset(("pattern", "gradient", "image", "fractal"))


def render_brush(brush, full, x0, y0, w, h):
    """Result pixels for drawing `brush` over the region of `full`."""
    kind, p = brush.kind, brush.params
    dst = full[y0:y0 + h, x0:x0 + w]
    if kind in SOURCE_KINDS:
        return over(dst, _source(kind, p, x0, y0, w, h))
    if kind == "erase":
        c = p.get("c")
        out = np.empty_like(dst)
        out[:] = (0, 0, 0, 0) if c is None else rgba_of(c)
        return out
    return _filter(kind, p, full, x0, y0, w, h)


# ── whole-image filters (image.<filter>()) ──────────────────────────
def bloom(full, threshold=180, intensity=150, radius=4.0, strength=1.0):
    intensity = int(intensity * strength)
    H, W = full.shape[:2]
    if intensity <= 0 or W < 2 or H < 2:
        return full.copy()
    half = full[0:(H // 2) * 2:2, 0:(W // 2) * 2:2]
    bright = np.where((lum(half) >= threshold)[..., None],
                      np.concatenate([half[..., :3], np.full(half.shape[:2] + (1,), 255, np.uint8)], -1), 0)
    halo = gaussian(bright.astype(np.uint8), radius * 0.5)
    up = np.repeat(np.repeat(halo, 2, 0), 2, 1)
    pad_h, pad_w = H - up.shape[0], W - up.shape[1]
    if pad_h or pad_w:
        up = np.pad(up, ((0, pad_h), (0, pad_w), (0, 0)), mode="edge")
    rgb = full[..., :3].astype(np.int32) + ((up[..., :3].astype(np.int32) * intensity) >> 8)
    return keep_alpha(full, c8(rgb))


def edgeglow(full, strength=220):
    H, W = full.shape[:2]
    if W < 3 or H < 3:
        return full.copy()
    lu = np.pad(lum(full), 1, mode="edge")
    tl, tc, tr = lu[:-2, :-2], lu[:-2, 1:-1], lu[:-2, 2:]
    ml, mr = lu[1:-1, :-2], lu[1:-1, 2:]
    bl, bc, br = lu[2:, :-2], lu[2:, 1:-1], lu[2:, 2:]
    gx = (tr + 2 * mr + br) - (tl + 2 * ml + bl)
    gy = (bl + 2 * bc + br) - (tl + 2 * tc + tr)
    mag = np.minimum(255, ((np.abs(gx) + np.abs(gy)) * strength) >> 8)
    a = full.astype(np.int32)
    lc = lum(full)[..., None]
    sat = np.clip(lc + (a[..., :3] - lc) * 2, 0, 255)
    out = keep_alpha(full, c8(sat * mag[..., None] // 255))
    return bloom(out, 40, 260, 4)


def wave(full, horizontal=4, vertical=4, strength=1.0, bilinear=False):
    H, W = full.shape[:2]
    phase = ticks() // 12
    amp_h, amp_v = horizontal * strength, vertical * strength
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    dx = amp_h * np.sin(((ys * 6 + phase) & 255) * (2 * math.pi / 256)) if amp_h else 0
    dy = amp_v * np.sin(((xs * 6 + phase + 64) & 255) * (2 * math.pi / 256)) if amp_v else 0
    sx = np.clip(np.rint(xs + dx).astype(np.int64), 0, W - 1)
    sy = np.clip(np.rint(ys + dy).astype(np.int64), 0, H - 1)
    return keep_alpha(full, full[sy, sx, :3])


def zoom(full, strength=200):
    H, W = full.shape[:2]
    cx, cy = W // 2, H // 2
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    maxdz = strength * 110 // 255
    acc = np.zeros((H, W, 3), np.int32)
    for k in range(8):
        scale = 256 - (maxdz * k) // 7
        sx = np.clip(cx + (((xs - cx) * scale) >> 8), 0, W - 1)
        sy = np.clip(cy + (((ys - cy) * scale) >> 8), 0, H - 1)
        acc += full[sy, sx, :3]
    return keep_alpha(full, c8(acc // 8))


def _pk(*rgb):
    r, g, b = rgb
    return (r, g, b, 255)


GAMEBOY = [_pk(40, 44, 8), _pk(56, 74, 14), _pk(104, 114, 30), _pk(182, 172, 60)]
CGA = [_pk(0, 0, 0), _pk(85, 255, 255), _pk(255, 85, 255), _pk(255, 255, 255)]
SYNTHWAVE = [_pk(252, 248, 211), _pk(124, 11, 127), _pk(70, 13, 110), _pk(249, 7, 153),
             _pk(136, 28, 176), _pk(76, 19, 148), _pk(44, 16, 129), _pk(41, 236, 255),
             _pk(8, 6, 53), _pk(255, 156, 99), _pk(253, 218, 66), _pk(253, 250, 93)]
C64 = [_pk(0, 0, 0), _pk(255, 255, 255), _pk(136, 0, 0), _pk(170, 255, 238),
       _pk(204, 68, 204), _pk(0, 204, 85), _pk(0, 0, 170), _pk(238, 238, 119),
       _pk(221, 136, 85), _pk(102, 68, 0), _pk(255, 119, 119), _pk(51, 51, 51),
       _pk(119, 119, 119), _pk(170, 255, 102), _pk(0, 136, 255), _pk(187, 187, 187)]
