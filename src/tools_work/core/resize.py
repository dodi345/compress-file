"""Resize images to a target box: contain, cover (crop) or stretch."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageOps

from . import imaging
from .errors import InvalidOptionError, check_range

FIT_MODES = ("contain", "cover", "stretch")
OUTPUT_FORMATS = (None, "jpeg", "png", "webp", "tiff", "bmp")
_ALIASES = {"jpg": "jpeg", "tif": "tiff", "": None, "keep": None}


@dataclass(frozen=True)
class ResizeOptions:
    width: int = 1080
    height: int = 1080
    fit: str = "contain"        # contain | cover | stretch
    upscale: bool = False       # allow enlarging images smaller than the box
    format: str | None = None   # None = same format as the original
    quality: int = 85           # JPEG/WebP quality
    keep_metadata: bool = False # keep EXIF (camera info, GPS)
    suffix: str = ""            # added to output file names: photo.jpg -> photo_1080.jpg

    def __post_init__(self) -> None:
        fmt = _ALIASES.get(self.format, self.format) if self.format is not None else None
        object.__setattr__(self, "format", fmt)
        check_range("width", self.width, 1, 100_000)
        check_range("height", self.height, 1, 100_000)
        check_range("quality", self.quality, 1, 100)
        if self.fit not in FIT_MODES:
            raise InvalidOptionError("fit must be contain, cover or stretch")
        if fmt not in OUTPUT_FORMATS:
            raise InvalidOptionError("format must be jpg, png, webp, tiff or bmp")
        if any(c in self.suffix for c in '/\\:*?"<>|') or self.suffix in (".", ".."):
            raise InvalidOptionError("file name suffix contains characters not allowed in file names")


@dataclass(frozen=True)
class ResizeResult:
    data: bytes
    format: str
    size: tuple[int, int]


def fit_image(im: Image.Image, box: tuple[int, int], fit: str, upscale: bool) -> Image.Image:
    """Pure geometry: return `im` resized into `box` with the given fit mode.

    Without upscale, nothing is ever enlarged: "cover" then crops to the box's
    proportions at the original resolution, and "stretch" clamps each side.
    """
    w, h = im.size
    bw, bh = box
    if fit == "contain":
        if not upscale and w <= bw and h <= bh:
            return im
        return ImageOps.contain(im, box, Image.Resampling.LANCZOS)
    if fit == "cover":
        scale = max(bw / w, bh / h)
        if not upscale and scale > 1:
            box = (max(1, round(bw / scale)), max(1, round(bh / scale)))
        return ImageOps.fit(im, box, Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    if fit == "stretch":
        size = box if upscale else (min(bw, w), min(bh, h))
        return im if size == im.size else im.resize(size, Image.Resampling.LANCZOS)
    raise InvalidOptionError("fit must be contain, cover or stretch")


def resize(data: bytes, source_format: str, options: ResizeOptions) -> ResizeResult:
    im = imaging.upright(imaging.open_image(data))
    fmt = options.format or source_format
    meta = imaging.metadata(im, keep_exif=options.keep_metadata)
    im = imaging.convert_for_format(im, fmt)
    im = fit_image(im, (options.width, options.height), options.fit, options.upscale)
    return ResizeResult(imaging.encode(im, fmt, options.quality, meta), fmt, im.size)
