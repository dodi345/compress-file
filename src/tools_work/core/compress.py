"""Compress images (JPEG / PNG / WebP) without visibly changing them."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from . import imaging
from .errors import InvalidOptionError, UnsupportedFileError, check_range

OUTPUT_FORMATS = ("keep", "jpeg", "png", "webp")
# With format="keep", formats that compress poorly are re-saved as PNG (lossless).
_KEEP_AS = {"jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "png", "bmp": "png", "tiff": "png"}


@dataclass(frozen=True)
class CompressOptions:
    format: str = "keep"          # keep | jpeg (or jpg) | png | webp
    quality: int = 80             # JPEG/WebP quality, 1-100
    min_quality: int = 40         # lowest quality target_kb may use
    target_kb: int | None = None  # try to fit each JPEG/WebP under this size
    max_size: int | None = None   # longest side in pixels; never enlarges
    png_colors: int | None = None # lossy PNG: palette size 2-256
    keep_metadata: bool = False   # keep EXIF (camera info, GPS)
    background: imaging.RGB = imaging.WHITE  # behind transparency when saving JPEG
    always_convert: bool = False  # always return the target format; original only if already in it

    def __post_init__(self) -> None:
        fmt = "jpeg" if self.format == "jpg" else self.format
        object.__setattr__(self, "format", fmt)
        if fmt not in OUTPUT_FORMATS:
            raise InvalidOptionError("format must be keep, jpg, png or webp")
        check_range("quality", self.quality, 1, 100)
        check_range("lowest quality", self.min_quality, 1, 100)
        if self.min_quality > self.quality:
            raise InvalidOptionError("lowest quality cannot be higher than quality")
        check_range("target size (KB)", self.target_kb, 1, 10_000_000)
        check_range("max size", self.max_size, 1, 100_000)
        check_range("PNG colours", self.png_colors, 2, 256)
        if len(self.background) != 3 or not all(0 <= c <= 255 for c in self.background):
            raise InvalidOptionError("background must be an RGB colour")


@dataclass(frozen=True)
class CompressResult:
    data: bytes           # compressed bytes, or the original when kept_original
    format: str           # format of `data`
    kept_original: bool   # True when compressing didn't help (or image is animated)
    note: str = ""        # e.g. "q=76" or why the original was kept


def output_format(source_format: str, options: CompressOptions) -> str:
    return _KEEP_AS[source_format] if options.format == "keep" else options.format


def compress(data: bytes, source_format: str, options: CompressOptions) -> CompressResult:
    """Compress image bytes. Never returns something bigger than the input,
    except when the image was downscaled for max_size."""
    im = imaging.open_image(data)
    fmt = output_format(source_format, options)
    # MPO = JPEG with extra embedded images (camera preview, HDR gain map): frame 1 is the photo itself.
    # Only always_convert treats it as a still; the browser tool keeps its old behaviour (kept as-is).
    camera_jpeg = options.always_convert and im.format == "MPO"
    if getattr(im, "is_animated", False) and not camera_jpeg:
        if options.always_convert and fmt != source_format:
            raise UnsupportedFileError("animated images can't be converted")
        return CompressResult(data, source_format, True, "animated image, kept as-is")

    im = imaging.upright(im)
    meta = imaging.metadata(im, keep_exif=options.keep_metadata)

    resized = False
    if options.max_size and max(im.size) > options.max_size:
        im.thumbnail((options.max_size, options.max_size), Image.Resampling.LANCZOS)
        resized = True

    im = imaging.convert_for_format(im, fmt, options.background)
    if fmt == "png" and options.png_colors:
        im = imaging.quantize(im, options.png_colors)

    out, note = _encode_to_target(im, fmt, meta, options)
    may_keep = not options.always_convert or fmt == source_format
    if len(out) >= len(data) and not resized and may_keep:
        return CompressResult(data, source_format, True,
                              f"compressed version was bigger ({len(out) / 1024:.1f} KB)")
    return CompressResult(out, fmt, False, note)


def _encode_to_target(im: Image.Image, fmt: str, meta: dict,
                      options: CompressOptions) -> tuple[bytes, str]:
    """Encode at options.quality, or binary-search the highest quality that fits target_kb."""
    if fmt == "png":  # lossless: quality doesn't apply
        return imaging.encode(im, fmt, meta=meta), ""

    data = imaging.encode(im, fmt, options.quality, meta)
    target = options.target_kb * 1024 if options.target_kb else None
    if target is None or len(data) <= target:
        return data, f"q={options.quality}"

    lo, hi = options.min_quality, options.quality - 1
    best: tuple[bytes, int] | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = imaging.encode(im, fmt, mid, meta)
        if len(candidate) <= target:
            best, lo = (candidate, mid), mid + 1
        else:
            hi = mid - 1
    if best:
        return best[0], f"q={best[1]}"
    return imaging.encode(im, fmt, options.min_quality, meta), \
        f"q={options.min_quality}, target not reached"
