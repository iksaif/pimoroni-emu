"""Tests for the hitherdither mock (Pillow-only, numpy optional)."""

import pytest
from PIL import Image

from emulator.mocks import hitherdither

PALETTE = [0x000000, 0xFFFFFF, 0xFF0000]


def _gradient(w=16, h=8):
    img = Image.new("RGB", (w, h))
    img.putdata([(x * 255 // (w - 1), 0, 0) for _y in range(h) for x in range(w)])
    return img


def test_palette_accepts_uint24_and_tuples():
    p1 = hitherdither.palette.Palette(PALETTE)
    p2 = hitherdither.palette.Palette([(0, 0, 0), (255, 255, 255), (255, 0, 0)])
    assert list(p1) == list(p2) == [(0, 0, 0), (255, 255, 255), (255, 0, 0)]
    assert len(p1) == 3


def test_bayer_matrix():
    assert hitherdither.ordered.bayer.B(2) == [[0, 2], [3, 1]]
    m = hitherdither.ordered.bayer.B(8)
    assert sorted(v for row in m for v in row) == list(range(64))


@pytest.mark.parametrize("use_numpy", [True, False])
@pytest.mark.parametrize("method", ["bayer", "cluster", "yliluoma", "diffusion"])
def test_dithering_outputs_palette_image(monkeypatch, use_numpy, method):
    if use_numpy:
        pytest.importorskip("numpy")
    else:
        monkeypatch.setattr(hitherdither, "_np", None)
    palette = hitherdither.palette.Palette(PALETTE)
    img = _gradient()
    if method == "bayer":
        out = hitherdither.ordered.bayer.bayer_dithering(img, palette, [64, 64, 64], order=4)
    elif method == "cluster":
        out = hitherdither.ordered.cluster.cluster_dot_dithering(img, palette, [64, 64, 64], order=4)
    elif method == "yliluoma":
        out = hitherdither.ordered.yliluoma.yliluomas_1_ordered_dithering(img, palette, order=4)
    else:
        out = hitherdither.diffusion.error_diffusion_dithering(img, palette, method="stucki")
    assert out.mode == "P"
    assert out.size == img.size
    colours = {c for _, c in out.convert("RGB").getcolors()}
    assert colours <= {(0, 0, 0), (255, 255, 255), (255, 0, 0)}
    # A black->red gradient should use both ends, and dithering mixes them
    assert (0, 0, 0) in colours and (255, 0, 0) in colours
    # The example does `image_dithered.convert("P")`
    assert out.convert("P").mode == "P"


def test_numpy_and_pure_python_agree(monkeypatch):
    pytest.importorskip("numpy")
    palette = hitherdither.palette.Palette(PALETTE)
    img = _gradient()
    a = hitherdither.ordered.bayer.bayer_dithering(img, palette, [64, 64, 64], order=8)
    monkeypatch.setattr(hitherdither, "_np", None)
    b = hitherdither.ordered.bayer.bayer_dithering(img, palette, [64, 64, 64], order=8)
    assert a.tobytes() == b.tobytes()


def test_unknown_diffusion_method():
    with pytest.raises(ValueError):
        hitherdither.diffusion.error_diffusion_dithering(_gradient(), hitherdither.palette.Palette(PALETTE), "nope")


def test_register():
    modules = {}
    hitherdither.register(modules)
    assert modules["hitherdither.ordered.bayer"].bayer_dithering is hitherdither.bayer_dithering
    assert modules["hitherdither"] is hitherdither
