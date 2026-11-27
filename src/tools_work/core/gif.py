"""Resize animated GIFs without losing frames or timing."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageSequence

from . import imaging
from .errors import check_range


@dataclass(frozen=True)
class GifOptions:
    scale: float = 0.5          # 0.5 = half the width and height
    width: int | None = None    # exact width in pixels; overrides scale

    def __post_init__(self) -> None:
        check_range("scale", self.scale, 0.01, 4)
        check_range("width", self.width, 1, 10_000)


def resize_gif(data: bytes, options: GifOptions) -> bytes:
    im = imaging.open_image(data)
    scale = options.width / im.width if options.width else options.scale
    size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))

    frames, durations = [], []
    for frame in ImageSequence.Iterator(im):
        # each frame can have its own duration (ms)
        durations.append(frame.info.get("duration", im.info.get("duration", 100)))
        frames.append(frame.convert("RGBA").resize(size, Image.Resampling.LANCZOS))
    loop = im.info.get("loop", 0)  # 0 = forever

    save = dict(format="GIF", optimize=True, disposal=2)  # disposal=2 keeps transparency right
    if len(frames) > 1:
        save.update(save_all=True, append_images=frames[1:], duration=durations, loop=loop)
    buf = io.BytesIO()
    frames[0].save(buf, **save)
    return buf.getvalue()
