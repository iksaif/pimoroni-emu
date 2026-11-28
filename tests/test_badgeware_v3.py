"""Unit tests for the badgeware v3 (PicoVector 3.x) mock API.

These exercise the mock directly (no app, no display) against the
behaviour documented in vendor/picovector-micropython/api/*.py. The
badgeware API is injected into builtins by the fixture, as on-device.
"""
# ruff: noqa: F821

import builtins
import math
import sys
from pathlib import Path

import pytest

from emulator import get_state
from emulator.devices import get_device


@pytest.fixture()
def bw():
    """Install the badgeware builtins for a Tufty 2350."""
    st = get_state()
    saved = dict(st)
    st["device"] = get_device("tufty")
    st["headless"] = True
    import os

    from emulator.mocks import badgeware_tufty, install_mocks, uninstall_mocks
    cwd = os.getcwd()
    install_mocks(device_name="tufty")  # also runs install_badgeware()
    try:
        yield badgeware_tufty
    finally:
        uninstall_mocks()
        os.chdir(cwd)
        st.clear()
        st.update(saved)


# Font-backed tests need the vendor submodules (CI checks out without them).
needs_vendor_fonts = pytest.mark.skipif(
    not (Path(__file__).resolve().parents[1] / "vendor/tufty2350/romfs/fonts/sins.ppf").exists(),
    reason="vendor/tufty2350 submodule not checked out",
)


def px(img, x, y):
    """Stored rgb24 at (x, y), -1 if transparent."""
    return img._get24(x, y)


# ── value types ──────────────────────────────────────────────────────
def test_color_is_packed_int_with_components(bw):
    c = color.rgb(10, 20, 30, 40)
    assert int(c) == 0x0A141E28
    assert (c.r, c.g, c.b, c.a) == (10, 20, 30, 40)
    assert c.with_alpha(255).a == 255
    assert color.rgb(1, 2, 3) == color.rgb(1, 2, 3)


def test_color_hsv_takes_0_255_ints(bw):
    red = color.hsv(0, 255, 255)
    assert (red.r, red.g, red.b) == (255, 0, 0)
    # v2-era 0..1 floats still accepted
    assert color.hsv(0.0, 1.0, 1.0).r == 255


def test_color_oklch_roughly_matches_srgb(bw):
    white = color.oklch(255, 0, 0)
    assert white.r > 250 and white.g > 250 and white.b > 250
    assert color.oklch(0, 0, 0).r < 5


def test_tufty_palette_uses_tinted_black_and_white(bw):
    assert (color.black.r, color.black.g, color.black.b) == (0x14, 0x1E, 0x28)
    assert (color.white.r, color.white.g, color.white.b) == (0xDE, 0xEE, 0xD6)
    assert color.transparent.a == 0


def test_mat3_rotates_in_degrees_and_chains(bw):
    m = mat3().translate(10, 0).rotate(90).scale(2)
    x, y = m.apply(1, 0)
    assert (round(x, 6), round(y, 6)) == (10.0, 2.0)
    inv = m.inverse()
    assert tuple(round(v, 6) for v in inv.apply(x, y)) == (1.0, 0.0)


def test_rect_helpers(bw):
    r = rect(0, 0, 10, 10)
    assert r.contains(vec2(5, 5)) and not r.contains(vec2(10, 10))
    assert r.intersection(rect(5, 5, 10, 10)) == rect(5, 5, 5, 5)
    assert (r.r, r.b) == (10, 10)


def test_tween_eases_between_endpoints(bw):
    t = tween(0, 100, duration=1000, easing=tween.QUAD_IN)
    assert t.at(0) == 0 and t.at(1000) == 100
    assert t.at(500) == pytest.approx(25)


def test_algorithm_clip_line(bw):
    a, b = vec2(-10, 5), vec2(20, 5)
    assert algorithm.clip_line(a, b, rect(0, 0, 10, 10))
    assert (a.x, b.x) == (0, 10)
    assert not algorithm.clip_line(vec2(-5, -5), vec2(-1, -1), rect(0, 0, 10, 10))


# ── fonts ────────────────────────────────────────────────────────────
@needs_vendor_fonts
def test_font_namespace_resolves_rom_fonts(bw):
    f = font.sins
    assert isinstance(f, pixel_font)
    assert "sins" in dir(font)
    with pytest.raises(AttributeError):
        font.does_not_exist
    assert isinstance(font.load("sins"), pixel_font)


@needs_vendor_fonts
def test_pixel_font_integer_scale(bw):
    img = image(200, 50)
    img.font = font.sins
    w1, h1 = img.measure_text("Hello")
    w2, h2 = img.measure_text("Hello", 2)
    assert (w2, h2) == (w1 * 2, h1 * 2)


# ── image drawing ────────────────────────────────────────────────────
def test_new_image_is_transparent_and_clear_fills(bw):
    img = image(4, 4)
    assert px(img, 0, 0) == -1
    img.pen = color.rgb(255, 0, 0)
    img.clear()
    assert px(img, 3, 3) == 0xFF0000


def test_alpha_pen_blends(bw):
    img = image(2, 2)
    img.pen = color.rgb(0, 0, 0)
    img.clear()
    img.pen = color.rgb(255, 255, 255, 128)
    img.rectangle(0, 0, 2, 2)
    v = px(img, 0, 0)
    assert 0x7A <= (v >> 16) & 255 <= 0x84


def test_clip_restricts_drawing(bw):
    img = image(10, 10)
    img.pen = color.rgb(0, 0, 0)
    img.clear()
    img.clip = rect(2, 2, 3, 3)
    img.pen = color.rgb(255, 255, 255)
    img.clear()
    assert px(img, 1, 1) == 0 and px(img, 3, 3) == 0xFFFFFF and px(img, 6, 6) == 0


def test_window_is_a_shared_view(bw):
    img = image(10, 10)
    win = img.window(4, 4, 3, 3)
    assert (win.width, win.height) == (3, 3)
    win.pen = color.rgb(0, 255, 0)
    win.clear()
    assert px(img, 4, 4) == 0x00FF00 and px(img, 6, 6) == 0x00FF00
    assert px(img, 3, 3) == -1 and px(img, 7, 7) == -1


def test_regular_polygon_takes_radius_then_sides(bw):
    s = shape.regular_polygon(0, 0, 10, 6)
    assert len(s.contours()[0]) == 6
    b = s.bounds()
    assert b.h == pytest.approx(20, abs=0.01)


def test_pie_starts_at_twelve_oclock(bw):
    img = image(21, 21)
    img.pen = color.rgb(255, 255, 255)
    img.shape(shape.pie(10, 10, 10, 0, 90))  # top-right quadrant
    assert px(img, 14, 5) == 0xFFFFFF
    assert px(img, 5, 5) == -1 and px(img, 14, 15) == -1


def test_nonzero_fill_rule_fills_star_centre(bw):
    pts = [vec2(10 + 9 * math.sin(i * 4 * math.pi / 5), 10 - 9 * math.cos(i * 4 * math.pi / 5))
           for i in range(5)]
    for rule, expect in ((image.EVEN_ODD, -1), (image.NON_ZERO, 0xFFFFFF)):
        img = image(21, 21)
        img.fill_rule = rule
        img.pen = color.rgb(255, 255, 255)
        img.shape(shape.custom(pts))
        assert px(img, 10, 10) == expect


def test_gradient_brush(bw):
    img = image(11, 1)
    img.pen = brush.gradient(brush.LINEAR, 0, 0, 11, 0, [(0, color.rgb(0, 0, 0)), (1, color.rgb(255, 255, 255))])
    img.clear()
    assert (px(img, 0, 0) >> 16) < (px(img, 5, 0) >> 16) < (px(img, 10, 0) >> 16)


def test_pattern_brush_alternates(bw):
    img = image(2, 2)
    img.pen = brush.pattern(color.rgb(255, 255, 255), color.rgb(0, 0, 0), 3)  # checkerboard
    img.clear()
    assert px(img, 0, 0) != px(img, 1, 0)
    assert px(img, 0, 0) == px(img, 1, 1)


def test_erase_brush_punches_transparency(bw):
    img = image(2, 2)
    img.pen = color.rgb(255, 0, 0)
    img.clear()
    img.pen = brush.erase()
    img.rectangle(0, 0, 1, 1)
    assert px(img, 0, 0) == -1 and px(img, 1, 1) == 0xFF0000


def test_blit_skips_transparent_and_honours_alpha(bw):
    src = image(2, 1)
    src.pen = color.rgb(255, 255, 255)
    src.put(0, 0)
    dst = image(2, 1)
    dst.pen = color.rgb(0, 0, 255)
    dst.clear()
    dst.blit(src, vec2(0, 0))
    assert px(dst, 0, 0) == 0xFFFFFF and px(dst, 1, 0) == 0x0000FF


def test_spritesheet_cells_and_clamping(bw):
    sheet_img = image(4, 2)
    for x in range(4):
        sheet_img.pen = color.rgb(x * 60, 0, 0)
        sheet_img.rectangle(x, 0, 1, 2)
    sheet = sheet_img.spritesheet(4, 1)
    assert sheet.sprites == 4
    assert (sheet.sprite(2).width, sheet.sprite(2).height) == (1, 2)
    assert px(sheet.sprite(2), 0, 0) == (120 << 16)
    assert px(sheet.sprite(-1), 0, 0) == (180 << 16)  # negative counts from the end
    assert px(sheet.sprite(99), 0, 0) == (180 << 16)  # clamps


# ── text layout ──────────────────────────────────────────────────────
@needs_vendor_fonts
def test_text_rect_wraps_and_sets_caret(bw):
    img = image(60, 60)
    img.font = font.sins
    lh = font.sins.height
    bb = img.text("one two three four five six", rect(0, 0, 40, 60))
    assert bb.h > lh  # wrapped onto several lines
    assert img.cursor.x == 0 and img.cursor.y == pytest.approx(bb.h + 0, abs=lh)


@needs_vendor_fonts
def test_text_caret_mode_advances_lines(bw):
    img = image(60, 60)
    img.font = font.sins
    img.cursor = vec2(5, 0)
    img.text("a")
    img.text("b")
    assert img.cursor.x == 5 and img.cursor.y == 2 * font.sins.height


@needs_vendor_fonts
def test_text_markup_pen_and_glyph_renderer(bw):
    img = image(60, 20)
    img.font = font.sins
    calls = []
    add_glyph("dot", lambda im, params, measure: 7 if measure else calls.append(params))
    w_plain = img.measure_text("ab")[0]
    w_markup = img.measure_text("a[dot:x,y]b")[0]
    assert w_markup == w_plain + 7
    img.text("[pen:255,0,0]a[dot:x,y]b", 0, 0)
    assert calls == [("x", "y")]
    assert (int(img.pen) >> 8) == 0xFF0000


def test_screen_mode_switches_resolution(bw):
    scr = builtins.screen
    assert (scr.width, scr.height) == (160, 120)
    badge.mode(HIRES)
    assert (scr.width, scr.height) == (320, 240)
    badge.mode(LORES)
    assert (scr.width, scr.height) == (160, 120)


# ── raw buffers (raycast-style framebuffer access) ───────────────────
@pytest.mark.skipif(sys.version_info < (3, 12), reason="__buffer__ needs Python 3.12+")
def test_memoryview_of_image_shares_pixels(bw):
    img = image(4, 2)
    img.pen = color.rgb(255, 0, 0)
    img.clear()
    mv = memoryview(img)
    assert mv.nbytes == 4 * 2 * 4
    mv.cast("B")[0:4] = bytes((0, 255, 0, 255))  # RGBA byte order, like PicoVector
    assert px(img, 0, 0) == 0x00FF00


@pytest.mark.skipif(sys.version_info < (3, 12), reason="__buffer__ needs Python 3.12+")
def test_viper_ptr32_writes_whole_pixels(bw):
    import micropython

    @micropython.viper
    def clear(buf: ptr32, length: int):
        for i in range(length):
            buf[i] = 0

    img = image(3, 3)
    img.pen = color.rgb(255, 255, 255)
    img.clear()
    clear(memoryview(img), 9)
    assert all(px(img, x, y) == -1 for x in range(3) for y in range(3))


def test_viper_ptr32_on_bytearray(bw):
    import micropython

    @micropython.viper
    def fill(buf: ptr32, n: int):
        for i in range(n):
            buf[i] = 0x11223344

    b = bytearray(8)
    fill(b, 2)
    assert b == (0x11223344).to_bytes(4, sys.byteorder) * 2


# ── pixel filters / effect brushes ───────────────────────────────────
def _stripes(w=8, h=8):
    img = image(w, h)
    for x in range(w):
        img.pen = color.rgb(255, 255, 255) if x % 2 else color.rgb(0, 0, 0)
        img.rectangle(x, 0, 1, h)
    return img


def test_invert_filter(bw):
    img = _stripes()
    img.invert()
    assert px(img, 0, 0) == 0xFFFFFF and px(img, 1, 0) == 0


def test_blur_brush_inside_shape_only(bw):
    img = _stripes(16, 8)
    img.pen = brush.blur(2)
    img.rectangle(0, 0, 8, 8)
    v = px(img, 4, 4)
    assert 0 < (v >> 16) < 255           # blurred to grey inside
    assert px(img, 12, 4) in (0, 0xFFFFFF)  # untouched outside


def test_pixelate_brush(bw):
    img = _stripes()
    img.pen = brush.pixelate(4)
    img.clear()
    assert px(img, 1, 0) == px(img, 2, 0) == px(img, 3, 0) == px(img, 0, 0)


def test_monochrome_and_threshold(bw):
    img = image(2, 1)
    img.pen = color.rgb(255, 0, 0)
    img.clear()
    img.monochrome()
    r, g, b = (px(img, 0, 0) >> 16) & 255, (px(img, 0, 0) >> 8) & 255, px(img, 0, 0) & 255
    assert r == g == b == (77 * 255) >> 8  # upstream integer luminance
    img.onebit()
    assert px(img, 0, 0) == 0


def test_crt_darkens_scanlines(bw):
    img = image(20, 20)
    img.pen = color.rgb(200, 200, 200)
    img.clear()
    img.crt(2, 100)
    assert (px(img, 10, 10) >> 16) < (px(img, 10, 11) >> 16)


def test_bloom_brightens_around_highlights(bw):
    img = image(20, 20)
    img.pen = color.rgb(0, 0, 0)
    img.clear()
    img.pen = color.rgb(255, 255, 255)
    img.rectangle(8, 8, 4, 4)
    img.bloom(100, 255, 4)
    assert px(img, 6, 10) > 0


def test_palette_dither_maps_to_palette(bw):
    img = image(8, 8)
    img.pen = color.rgb(128, 128, 128)
    img.clear()
    img.palette_dither([color.rgb(0, 0, 0), color.rgb(255, 255, 255)])
    colours = {px(img, x, y) for x in range(8) for y in range(8)}
    assert colours <= {0, 0xFFFFFF} and len(colours) == 2


def test_run_clears_with_default_clear(bw):
    assert badge.default_clear == color.black and badge.default_pen == color.white


# ── MicroPython import semantics ─────────────────────────────────────
@needs_vendor_fonts
def test_slash_import_and_string_package_path(bw):
    import os
    os.chdir("/system/apps/demos")
    mod = __import__("/system/apps/demos/demos")
    assert isinstance(mod.__path__, str) and mod.__path__ == "/system/apps/demos/demos"
    assert "blur" in mod.demos
    blur = __import__(mod.demos["blur"])
    assert callable(blur.update)
