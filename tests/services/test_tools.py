import pytest

from tests.helpers import open_bytes, save
from tools_work.core.compress import CompressOptions
from tools_work.core.errors import UnsupportedFileError
from tools_work.core.gif import GifOptions
from tools_work.core.ip_export import ExportOptions
from tools_work.core.resize import ResizeOptions
from tools_work.services import tools


def test_registry_has_all_tools():
    assert set(tools.TOOLS) == {"compress", "resize", "gif", "excel"}
    assert ".gif" not in tools.get_tool("resize").accepts


@pytest.mark.parametrize("filename, opts, expected", [
    ("Photo.JPG", CompressOptions(), "Photo.JPG"),          # same format: exact name kept
    ("photo.jpeg", CompressOptions(format="webp"), "photo.webp"),
    ("scan.bmp", CompressOptions(), "scan.png"),            # bmp is re-saved as png
])
def test_compress_names(photo_jpeg, filename, opts, expected):
    data = photo_jpeg if not filename.endswith(".bmp") else save(open_bytes(photo_jpeg), "BMP")
    assert tools.process("compress", filename, data, opts).filename == expected


def test_kept_original_keeps_name(tiny_png):
    out = tools.process("compress", "blank.png", tiny_png, CompressOptions(format="webp"))
    assert (out.status, out.filename, out.data) == ("kept", "blank.png", tiny_png)


def test_resize_name_with_suffix(photo_jpeg):
    out = tools.process("resize", "a.jpg", photo_jpeg,
                        ResizeOptions(width=100, height=100, format="webp", suffix="_100"))
    assert out.filename == "a_100.webp" and out.note == "100×62 contain"


def test_gif_and_excel(animated_gif, ip_xlsx):
    assert tools.process("gif", "a.gif", animated_gif, GifOptions()).note == "50%"
    out = tools.process("excel", "ips.xlsx", ip_xlsx, ExportOptions())
    assert out.filename == "ips.txt" and "1 IP repaired" in out.note


def test_unsupported_extension(photo_jpeg):
    with pytest.raises(UnsupportedFileError, match="accepts: gif"):
        tools.process("gif", "a.jpg", photo_jpeg, GifOptions())


def test_unknown_tool():
    with pytest.raises(tools.UnknownToolError):
        tools.get_tool("nope")


def test_wrong_options_type_is_a_bug(photo_jpeg):
    with pytest.raises(TypeError):
        tools.process("compress", "a.jpg", photo_jpeg, GifOptions())
