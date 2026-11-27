"""Tool registry: one place that knows every tool, what it accepts and how it names output.

Both interfaces (CLI and web) go through `process()`, so they always behave the same.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any

from tools_work.core import compress, gif, imaging, ip_export, resize
from tools_work.core.errors import ToolError, UnsupportedFileError


class UnknownToolError(ToolError):
    """No tool with that name exists."""


@dataclass(frozen=True)
class FileOutput:
    filename: str      # name for the output file (no folders)
    data: bytes
    status: str = "ok" # "ok", or "kept" when the original is returned unchanged
    note: str = ""     # short detail shown to the user


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    accepts: frozenset[str]                                # lowercase extensions, e.g. ".jpg"
    options_type: type
    run: Callable[[PurePath, bytes, Any], FileOutput]
    output_name: Callable[[PurePath, Any], str]            # name when status is "ok"


# ---------------------------------------------------------------- compress ---

def _compress_name(src: PurePath, opts: compress.CompressOptions) -> str:
    source_format = imaging.format_for_ext(src.suffix)
    fmt = compress.output_format(source_format, opts)
    return src.name if fmt == source_format else src.stem + imaging.FORMAT_EXT[fmt]


def _compress(src: PurePath, data: bytes, opts: compress.CompressOptions) -> FileOutput:
    result = compress.compress(data, imaging.format_for_ext(src.suffix), opts)
    if result.kept_original:
        return FileOutput(src.name, data, "kept", result.note)
    return FileOutput(_compress_name(src, opts), result.data, "ok", result.note)


# ------------------------------------------------------------------ resize ---

def _resize_name(src: PurePath, opts: resize.ResizeOptions) -> str:
    ext = imaging.FORMAT_EXT[opts.format] if opts.format else src.suffix
    return f"{src.stem}{opts.suffix}{ext}"


def _resize(src: PurePath, data: bytes, opts: resize.ResizeOptions) -> FileOutput:
    result = resize.resize(data, imaging.format_for_ext(src.suffix), opts)
    w, h = result.size
    return FileOutput(_resize_name(src, opts), result.data, "ok", f"{w}×{h} {opts.fit}")


# --------------------------------------------------------------------- gif ---

def _gif(src: PurePath, data: bytes, opts: gif.GifOptions) -> FileOutput:
    note = f"width {opts.width}px" if opts.width else f"{opts.scale * 100:g}%"
    return FileOutput(src.name, gif.resize_gif(data, opts), "ok", note)


# ------------------------------------------------------------------- excel ---

def _excel_name(src: PurePath, _opts: ip_export.ExportOptions) -> str:
    return src.stem + ".txt"


def _excel(src: PurePath, data: bytes, opts: ip_export.ExportOptions) -> FileOutput:
    result = ip_export.export_ip_trx(data, src.suffix, opts)
    return FileOutput(_excel_name(src, opts), result.text.encode("utf-8"), "ok", result.stats.summary())


# ---------------------------------------------------------------- registry ---

TOOLS: dict[str, Tool] = {t.name: t for t in (
    Tool("compress", "Compress", imaging.IMAGE_EXTS, compress.CompressOptions,
         _compress, _compress_name),
    Tool("resize", "Resize", imaging.IMAGE_EXTS - {".gif"}, resize.ResizeOptions,
         _resize, _resize_name),
    Tool("gif", "Animated GIF", frozenset({".gif"}), gif.GifOptions,
         _gif, lambda src, _opts: src.name),
    Tool("excel", "Excel → TXT", ip_export.SPREADSHEET_EXTS, ip_export.ExportOptions,
         _excel, _excel_name),
)}


def get_tool(name: str) -> Tool:
    try:
        return TOOLS[name]
    except KeyError:
        raise UnknownToolError(f"unknown tool '{name}'") from None


def check_accepts(tool: Tool, filename: str) -> PurePath:
    """Return the file name as a path, or raise UnsupportedFileError."""
    src = PurePath(filename)
    if src.suffix.lower() not in tool.accepts:
        accepted = ", ".join(sorted(e.lstrip(".") for e in tool.accepts))
        raise UnsupportedFileError(
            f"{tool.title} can't use '{src.suffix or src.name}' files (accepts: {accepted})")
    return src


def process(tool_name: str, filename: str, data: bytes, options: Any) -> FileOutput:
    """Run one file through a tool. Raises ToolError subclasses for bad input."""
    tool = get_tool(tool_name)
    if not isinstance(options, tool.options_type):
        raise TypeError(f"{tool.name} expects {tool.options_type.__name__}, got {type(options).__name__}")
    src = check_accepts(tool, filename)
    if not data:
        raise UnsupportedFileError("file is empty")
    return tool.run(src, data, options)
