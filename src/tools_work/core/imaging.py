"""Shared image helpers used by the compress, resize and GIF tools."""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import InvalidFileError, UnsupportedFileError

# file extension -> Pillow format name
EXT_FORMAT: dict[str, str] = {
    ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp",
    ".gif": "gif", ".bmp": "bmp", ".tif": "tiff", ".tiff": "tiff",
}
# Pillow format name -> canonical extension for new files
FORMAT_EXT: dict[str, str] = {
    "jpeg": ".jpg", "png": ".png", "webp": ".webp", "gif": ".gif", "bmp": ".bmp", "tiff": ".tiff",
}
IMAGE_EXTS: frozenset[str] = frozenset(EXT_FORMAT)

RGB = tuple[int, int, int]
WHITE: RGB = (255, 255, 255)


def format_for_ext(ext: str) -> str:
    """'.JPG' -> 'jpeg'. Raises UnsupportedFileError for unknown extensions."""
    try:
        return EXT_FORMAT[ext.lower()]
    except KeyError:
        raise UnsupportedFileError(f"unsupported image type '{ext or '(none)'}'") from None


def open_image(data: bytes) -> Image.Image:
    """Decode image bytes (first frame loaded).

    Raises InvalidFileError for corrupt or non-image data, and for images so large
    they are probably a decompression bomb.
    """
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Image.DecompressionBombError:
        raise InvalidFileError("image has too many pixels to process safely") from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise InvalidFileError("not a valid image file") from None
    return im


def upright(im: Image.Image) -> Image.Image:
    """Apply the EXIF orientation to the pixels, so phone photos aren't sideways."""
    return ImageOps.exif_transpose(im)


def has_alpha(im: Image.Image) -> bool:
    return im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (
        im.mode == "P" and "transparency" in im.info)


def flatten(im: Image.Image, background: RGB = WHITE) -> Image.Image:
    """Put a transparent image on a solid background (for formats without alpha)."""
    rgba = im.convert("RGBA")
    out = Image.new("RGB", im.size, background)
    out.paste(rgba, mask=rgba.getchannel("A"))
    return out


def convert_for_format(im: Image.Image, fmt: str, background: RGB = WHITE) -> Image.Image:
    """Return the image in a pixel mode the target format can store."""
    alpha = has_alpha(im)
    if fmt == "jpeg":
        if alpha:
            return flatten(im, background)
        return im if im.mode in ("RGB", "L") else im.convert("RGB")
    if fmt == "png":
        if im.mode in ("1", "L", "LA", "P", "RGB", "RGBA", "I;16"):
            return im
        return im.convert("RGBA" if alpha else "RGB")
    if fmt in ("webp", "bmp", "tiff"):
        target = "RGBA" if alpha else "RGB"
        return im if im.mode == target else im.convert(target)
    raise UnsupportedFileError(f"can't save images as {fmt}")


def quantize(im: Image.Image, colors: int) -> Image.Image:
    """Reduce to a palette of `colors` colours (lossy PNG). Keeps transparency."""
    if im.mode in ("1", "P"):
        return im
    if has_alpha(im):
        # MEDIANCUT doesn't support RGBA; FASTOCTREE keeps the alpha channel
        return im.convert("RGBA").quantize(colors, method=Image.Quantize.FASTOCTREE)
    return im.convert("RGB").quantize(colors)


def metadata(im: Image.Image, keep_exif: bool) -> dict:
    """Save kwargs that carry metadata over. The colour profile is always kept."""
    meta = {}
    if im.info.get("icc_profile"):
        meta["icc_profile"] = im.info["icc_profile"]
    if keep_exif and im.info.get("exif"):
        meta["exif"] = im.info["exif"]
    return meta


def encode(im: Image.Image, fmt: str, quality: int = 85, meta: dict | None = None) -> bytes:
    """Encode with good web defaults for each format."""
    kwargs = dict(meta or {})
    if fmt == "jpeg":
        kwargs.update(quality=quality, optimize=True, progressive=True)
    elif fmt == "webp":
        kwargs.update(quality=quality, method=6)
    elif fmt == "png":
        kwargs.update(optimize=True)
    elif fmt == "tiff":
        kwargs.update(compression="tiff_lzw")
    elif fmt != "bmp":
        raise UnsupportedFileError(f"can't save images as {fmt}")
    if fmt == "bmp":
        kwargs.pop("exif", None)  # BMP can't store EXIF
    buf = io.BytesIO()
    im.save(buf, format=fmt.upper(), **kwargs)
    return buf.getvalue()
