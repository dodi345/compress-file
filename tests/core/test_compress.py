import io

import pytest
from PIL import Image

from tests.helpers import open_bytes, photo, save
from tools_work.core import imaging
from tools_work.core.compress import CompressOptions, compress
from tools_work.core.errors import InvalidFileError, InvalidOptionError, UnsupportedFileError


def test_jpeg_gets_smaller_and_stays_jpeg(photo_jpeg):
    r = compress(photo_jpeg, "jpeg", CompressOptions())
    assert not r.kept_original
    assert r.format == "jpeg"
    assert len(r.data) < len(photo_jpeg)
    assert open_bytes(r.data).format == "JPEG"
    assert r.note == "q=80"


def test_convert_to_webp(photo_jpeg):
    r = compress(photo_jpeg, "jpeg", CompressOptions(format="webp"))
    assert r.format == "webp"
    assert open_bytes(r.data).format == "WEBP"


def test_jpg_alias():
    assert CompressOptions(format="jpg").format == "jpeg"


def test_keeps_original_when_compression_doesnt_help(tiny_png):
    r = compress(tiny_png, "png", CompressOptions())
    assert r.kept_original
    assert r.data == tiny_png
    assert "bigger" in r.note


def test_animated_gif_is_kept(animated_gif):
    r = compress(animated_gif, "gif", CompressOptions())
    assert r.kept_original and r.data == animated_gif and "animated" in r.note


def test_target_size_lowers_quality(photo_jpeg):
    r = compress(photo_jpeg, "jpeg", CompressOptions(target_kb=60))
    assert len(r.data) <= 60 * 1024
    assert r.note.startswith("q=") and int(r.note[2:].split(",")[0]) < 80


def test_target_not_reached_is_reported(photo_jpeg):
    r = compress(photo_jpeg, "jpeg", CompressOptions(target_kb=1, min_quality=30))
    assert "target not reached" in r.note


def test_max_size_downscales(photo_jpeg):
    r = compress(photo_jpeg, "jpeg", CompressOptions(max_size=400))
    assert max(open_bytes(r.data).size) == 400


def test_rotation_applied_and_gps_stripped_by_default(rotated_jpeg):
    im = open_bytes(compress(rotated_jpeg, "jpeg", CompressOptions()).data)
    assert im.size == (200, 400)
    assert 0x8825 not in im.getexif()


def test_keep_metadata_keeps_gps_but_not_rotation_tag(rotated_jpeg):
    exif = open_bytes(compress(rotated_jpeg, "jpeg", CompressOptions(keep_metadata=True)).data).getexif()
    assert 0x8825 in exif
    assert exif.get(0x0112) in (None, 1)  # pixels are already upright


def test_transparent_to_jpeg_is_flattened_onto_background():
    im = Image.new("RGBA", (2, 1), (0, 0, 0, 0))
    im.putpixel((1, 0), (255, 0, 0, 255))
    out = imaging.convert_for_format(im, "jpeg", background=(0, 0, 255))
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (0, 0, 255)   # transparent -> background
    assert out.getpixel((1, 0)) == (255, 0, 0)   # opaque pixel unchanged


def test_never_bigger_even_when_converting(logo_png):
    # this simple logo is smaller as PNG than as JPEG, so the original is kept
    r = compress(logo_png, "png", CompressOptions(format="jpeg"))
    assert r.kept_original and r.format == "png" and r.data == logo_png


def test_png_colours_makes_palette_image(logo_png):
    r = compress(logo_png, "png", CompressOptions(png_colors=64))
    assert open_bytes(r.data).mode == "P"


@pytest.mark.parametrize("kwargs", [
    {"quality": 0}, {"quality": 101}, {"min_quality": 90, "quality": 80},
    {"format": "gif"}, {"png_colors": 1}, {"max_size": 0}, {"background": (300, 0, 0)},
])
def test_invalid_options(kwargs):
    with pytest.raises(InvalidOptionError):
        CompressOptions(**kwargs)


def test_not_an_image():
    with pytest.raises(InvalidFileError):
        compress(b"not an image", "png", CompressOptions())


# --- always_convert: the API needs the requested format every time ---

def test_always_convert_returns_webp_even_when_bigger(tiny_png):
    r = compress(tiny_png, "png", CompressOptions(format="webp", always_convert=True))
    assert not r.kept_original and r.format == "webp"
    assert open_bytes(r.data).format == "WEBP"


def test_always_convert_keeps_original_that_is_already_target_format(tiny_png):
    webp = compress(tiny_png, "png", CompressOptions(format="webp", always_convert=True)).data
    r = compress(webp, "webp", CompressOptions(format="webp", quality=100, always_convert=True))
    assert r.format == "webp" and open_bytes(r.data).format == "WEBP"
    assert len(r.data) <= len(webp)


def test_always_convert_rejects_animated_gif(animated_gif):
    with pytest.raises(UnsupportedFileError, match="animated"):
        compress(animated_gif, "gif", CompressOptions(format="webp", always_convert=True))


def test_static_gif_converts_to_webp():
    gif = save(Image.new("RGB", (50, 50), (200, 0, 0)), "GIF")
    r = compress(gif, "gif", CompressOptions(format="webp", always_convert=True))
    assert r.format == "webp" and open_bytes(r.data).format == "WEBP"


def test_always_convert_handles_camera_jpeg_with_embedded_preview():
    """Camera/phone JPEGs with an MPF preview or HDR gain map open as multi-frame MPO; frame 1 is the photo."""
    buf = io.BytesIO()
    photo(400, 300).save(buf, "MPO", save_all=True, append_images=[photo(160, 120)])
    data = buf.getvalue()
    assert imaging.open_image(data).format == "MPO"
    r = compress(data, "jpeg", CompressOptions(format="webp", always_convert=True))
    assert r.format == "webp" and open_bytes(r.data).size == (400, 300)
