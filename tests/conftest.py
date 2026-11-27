"""Shared fixtures: test files are generated in memory, so no sample data lives in the repo."""

from __future__ import annotations

import io

import pandas as pd
import pytest
from PIL import Image, ImageDraw

from tests.helpers import photo, save


@pytest.fixture
def photo_jpeg() -> bytes:
    return save(photo(1600, 1000), "JPEG", quality=97)


@pytest.fixture
def photo_png() -> bytes:
    return save(photo(800, 500), "PNG")


@pytest.fixture
def logo_png() -> bytes:
    """Transparent graphic."""
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(12):
        d.ellipse([i * 20, i * 20, 400 - i * 10, 400 - i * 10],
                  fill=(i * 20 % 255, 80, 255 - i * 20 % 255, 160))
    return save(im, "PNG")


@pytest.fixture
def tiny_png() -> bytes:
    """Already optimal: compressing can't make it smaller."""
    return save(Image.new("1", (300, 300), 1), "PNG", optimize=True)


@pytest.fixture
def rotated_jpeg() -> bytes:
    """Stored landscape 400x200, EXIF says rotate 90° (so it displays as 200x400), with GPS."""
    exif = Image.Exif()
    exif[0x0112] = 6                                   # orientation
    exif[0x8825] = {2: (1.0, 2.0, 3.0)}               # GPS info
    return save(photo(400, 200), "JPEG", quality=95, exif=exif.tobytes())


@pytest.fixture
def animated_gif() -> bytes:
    frames = [Image.new("RGB", (200, 100), (i * 60, 0, 255 - i * 60)) for i in range(4)]
    return save(frames[0], "GIF", save_all=True, append_images=frames[1:],
                duration=[100, 200, 300, 400], loop=0)


@pytest.fixture
def ip_xlsx() -> bytes:
    """IP column mixes text and a number, like Excel does with "192.168.100.200" in id-ID locale."""
    buf = io.BytesIO()
    df = pd.DataFrame({
        "ip_address": ["1.2.3.4", 192168100200, "2001:db8::1", "\\N", "1.2.3.4", "bogus"],
        "trx_id": ["A", "B", "C", "D", "A", "E"],
    })
    df.to_excel(buf, index=False)
    return buf.getvalue()


@pytest.fixture
def ip_csv() -> bytes:
    return b"IP_Address;TRX_ID\n1.2.3.4;A\n;B\n5.6.7.8;\n"
