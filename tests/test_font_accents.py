"""Accented letters in PicoGraphics bitmap text are drawn like on the device:
the ASCII base glyph plus a small diacritic mark."""

from emulator.mocks.fonts import get_font


def test_accent_pixels_above_lowercase_and_uppercase():
    font = get_font("bitmap8")
    # Marks sit above the glyph (negative rows), higher on capitals.
    assert font.get_accent_pixels("é") == [(2, -1), (3, -2)]
    assert font.get_accent_pixels("É") == [(2, -3), (3, -4)]
    assert all(row < 0 for _, row in font.get_accent_pixels("ë"))


def test_cedilla_hangs_below():
    font = get_font("bitmap8")
    assert all(row >= 6 for _, row in font.get_accent_pixels("ç"))


def test_plain_letters_have_no_accent():
    font = get_font("bitmap8")
    assert font.get_accent_pixels("e") == []
    assert font.get_accent_pixels("?") == []


def test_accented_letter_keeps_base_width():
    font = get_font("bitmap8")
    assert font.measure_text("Noël") == font.measure_text("Noel")
    assert font.get_char_data("é") == font.get_char_data("e")


def test_marks_clipped_to_narrow_glyphs():
    # 'i' is 3 columns wide: like the firmware, the mark is cut to fit.
    font = get_font("bitmap8")
    _, width = font.get_char_data("i")
    assert all(col < width for col, _ in font.get_accent_pixels("î"))
