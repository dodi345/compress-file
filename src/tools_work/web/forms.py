"""Turn submitted form fields (all strings) into typed tool options.

Only type conversion happens here; range checks live in the option dataclasses
in tools_work.core, so the CLI and the web apply exactly the same rules.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from tools_work.core.compress import CompressOptions
from tools_work.core.errors import InvalidOptionError
from tools_work.core.gif import GifOptions
from tools_work.core.ip_export import ExportOptions
from tools_work.core.resize import ResizeOptions

Form = Mapping[str, str]


def _text(form: Form, name: str, default: str = "") -> str:
    return (form.get(name) or default).strip()


def _int(form: Form, name: str, default: int | None = None) -> int | None:
    raw = _text(form, name)
    if raw == "":
        return default
    try:
        return int(float(raw))
    except ValueError:
        raise InvalidOptionError(f"{name.replace('_', ' ')} must be a number") from None


def _bool(form: Form, name: str) -> bool:
    return _text(form, name).lower() in ("1", "true", "on", "yes")


def _color(form: Form, name: str, default: str = "ffffff") -> tuple[int, int, int]:
    raw = _text(form, name, default).lstrip("#")
    try:
        if len(raw) != 6:
            raise ValueError
        return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        raise InvalidOptionError(f"{name} must be a hex colour like ffffff") from None


def compress_options(form: Form) -> CompressOptions:
    return CompressOptions(
        format=_text(form, "format", "keep"),
        quality=_int(form, "quality", 80),
        min_quality=_int(form, "min_quality", 40),
        target_kb=_int(form, "target_kb"),
        max_size=_int(form, "max_size"),
        png_colors=_int(form, "png_colors"),
        keep_metadata=_bool(form, "keep_metadata"),
        background=_color(form, "background"),
    )


def webp_options(form: Form) -> CompressOptions:
    """REST API /api/v1/webp: always WebP. min_quality is unused (no target_kb), so it can't clash with quality."""
    return CompressOptions(
        format="webp",
        quality=_int(form, "quality", 80),
        min_quality=1,
        max_size=_int(form, "max_size"),
        always_convert=True,
    )


def resize_options(form: Form) -> ResizeOptions:
    width, height = _int(form, "width"), _int(form, "height")
    if not width or not height:
        raise InvalidOptionError("enter both width and height")
    return ResizeOptions(
        width=width,
        height=height,
        fit=_text(form, "fit", "contain"),
        upscale=not _bool(form, "no_upscale"),
        format=_text(form, "format") or None,
        quality=_int(form, "quality", 85),
        keep_metadata=_bool(form, "keep_exif"),
        suffix=_text(form, "suffix"),
    )


def gif_options(form: Form) -> GifOptions:
    return GifOptions(scale=_int(form, "scale", 50) / 100, width=_int(form, "width"))


def excel_options(form: Form) -> ExportOptions:
    return ExportOptions(
        ip_column=_text(form, "ip_col", "ip_address"),
        trx_column=_text(form, "trx_col", "trx_id"),
        sheet=_text(form, "sheet") or None,
        fix_ip=_bool(form, "fix_ip"),
        validate_ip=_bool(form, "validate_ip"),
        dedup=_bool(form, "dedup"),
    )


PARSERS: dict[str, Callable[[Form], Any]] = {
    "compress": compress_options,
    "resize": resize_options,
    "gif": gif_options,
    "excel": excel_options,
}


def parse_options(tool_name: str, form: Form) -> Any:
    return PARSERS[tool_name](form)
