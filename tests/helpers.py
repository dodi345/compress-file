"""Helpers shared by the tests."""

from __future__ import annotations

import io

from PIL import Image, ImageFilter


def photo(w: int, h: int) -> Image.Image:
    """Noisy gradient: compresses like a real photo."""
    base = Image.linear_gradient("L").resize((w, h)).convert("RGB")
    noise = Image.effect_noise((w, h), 40).convert("RGB")
    return Image.blend(base, noise, 0.3).filter(ImageFilter.GaussianBlur(1))


def save(im: Image.Image, fmt: str, **kwargs) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def open_bytes(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))
