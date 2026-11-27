import pytest
from PIL import Image

from tests.helpers import open_bytes
from tools_work.core.errors import InvalidOptionError
from tools_work.core.resize import ResizeOptions, fit_image, resize


@pytest.mark.parametrize("fit, upscale, src, expected", [
    ("contain", False, (1600, 1000), (800, 500)),
    ("contain", False, (300, 200), (300, 200)),      # smaller: untouched
    ("contain", True, (300, 200), (800, 533)),
    ("cover", False, (1600, 1000), (800, 800)),
    ("cover", False, (300, 200), (200, 200)),        # crop to square, no enlarging
    ("cover", True, (300, 200), (800, 800)),
    ("stretch", False, (1600, 1000), (800, 800)),
    ("stretch", False, (300, 1000), (300, 800)),     # each side clamped
    ("stretch", True, (300, 200), (800, 800)),
])
def test_fit_modes(fit, upscale, src, expected):
    out = fit_image(Image.new("RGB", src), (800, 800), fit, upscale)
    assert out.size == expected


def test_resize_keeps_format(photo_jpeg):
    r = resize(photo_jpeg, "jpeg", ResizeOptions(width=400, height=400))
    assert r.format == "jpeg" and r.size == (400, 250)
    assert open_bytes(r.data).size == (400, 250)


def test_resize_converts_format(photo_jpeg):
    r = resize(photo_jpeg, "jpeg", ResizeOptions(width=300, height=300, fit="cover", format="webp"))
    assert open_bytes(r.data).format == "WEBP" and r.size == (300, 300)


def test_rotated_photo_is_upright(rotated_jpeg):
    r = resize(rotated_jpeg, "jpeg", ResizeOptions(width=100, height=100))
    assert r.size == (50, 100)


def test_transparent_to_jpeg(logo_png):
    r = resize(logo_png, "png", ResizeOptions(width=100, height=100, format="jpg"))
    assert open_bytes(r.data).mode == "RGB"


@pytest.mark.parametrize("kwargs", [
    {"width": 0}, {"fit": "fill"}, {"format": "gif"}, {"quality": 0},
    {"suffix": "/../evil"}, {"suffix": "a\\b"},
])
def test_invalid_options(kwargs):
    with pytest.raises(InvalidOptionError):
        ResizeOptions(**kwargs)
