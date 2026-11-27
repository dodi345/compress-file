import pytest
from PIL import ImageSequence

from tests.helpers import open_bytes
from tools_work.core.errors import InvalidFileError, InvalidOptionError
from tools_work.core.gif import GifOptions, resize_gif


def test_keeps_frames_and_timing(animated_gif):
    im = open_bytes(resize_gif(animated_gif, GifOptions(scale=0.5)))
    assert im.size == (100, 50)
    assert im.n_frames == 4
    assert [f.info["duration"] for f in ImageSequence.Iterator(im)] == [100, 200, 300, 400]


def test_width_overrides_scale(animated_gif):
    assert open_bytes(resize_gif(animated_gif, GifOptions(scale=0.1, width=60))).size == (60, 30)


def test_tiny_scale_never_zero(animated_gif):
    assert min(open_bytes(resize_gif(animated_gif, GifOptions(scale=0.01))).size) >= 1


@pytest.mark.parametrize("kwargs", [{"scale": 0}, {"scale": 5}, {"width": 0}])
def test_invalid_options(kwargs):
    with pytest.raises(InvalidOptionError):
        GifOptions(**kwargs)


def test_not_an_image():
    with pytest.raises(InvalidFileError):
        resize_gif(b"GIF89a broken", GifOptions())
