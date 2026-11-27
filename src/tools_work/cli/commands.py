"""Subcommands. Each `add_*` function registers one command and its handler."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any

from tools_work.config import Settings
from tools_work.core.compress import CompressOptions
from tools_work.core.gif import GifOptions
from tools_work.core.ip_export import ExportOptions
from tools_work.core.resize import ResizeOptions
from tools_work.services import batch, tools

Formatter = argparse.ArgumentDefaultsHelpFormatter


# ---------------------------------------------------------------- helpers ---

def _hex_color(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    try:
        if len(v) != 6:
            raise ValueError
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        raise argparse.ArgumentTypeError("use a hex colour like ffffff") from None


def _size(value: str) -> tuple[int, int]:
    try:
        w, h = value.lower().split("x", 1)
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, e.g. 1080x1080") from None


def _add_batch_args(p: argparse.ArgumentParser, tool: str) -> None:
    p.add_argument("inputs", nargs="+", help="files and/or folders")
    p.add_argument("-o", "--output", default=f"output/{tool}", help="output folder")
    p.add_argument("--no-recursive", action="store_true", help="don't look inside subfolders")
    p.add_argument("--overwrite", action="store_true", help="replace files already in the output folder")
    p.add_argument("--dry-run", action="store_true", help="show what would happen, write nothing")
    p.add_argument("-j", "--workers", type=int, default=os.cpu_count() or 1,
                   help="files processed in parallel")


def _kb(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.2f} MB"


def _show(p: Path | None) -> str:
    if p is None:
        return "-"
    try:
        return str(p.relative_to(Path.cwd()))
    except ValueError:
        return str(p)


def _run_batch(args: argparse.Namespace, tool_name: str, options: Any) -> int:
    """Shared by every file command: collect inputs, run the batch, print results."""
    output_dir = Path(args.output).expanduser()
    tool = tools.get_tool(tool_name)
    files, warnings = batch.collect_files(args.inputs, tool.accepts, output_dir,
                                          recursive=not args.no_recursive)
    for w in warnings:
        print(f"[WARN] {w}", file=sys.stderr)
    if not files:
        print("No matching files found.")
        return 1

    tags = {"ok": "[OK]  ", "kept": "[KEEP]", "skipped": "[SKIP]", "error": "[ERROR]"}
    counts = dict.fromkeys(tags, 0)
    total_in = total_out = 0
    for item in batch.run_batch(tool_name, options, files, output_dir, overwrite=args.overwrite,
                                dry_run=args.dry_run, workers=max(1, args.workers)):
        counts[item.status] += 1
        note = f"  ({item.note})" if item.note else ""
        if item.status in ("ok", "kept"):
            total_in += item.original_size
            total_out += item.output_size
            change = 100 * (item.output_size / item.original_size - 1) if item.original_size else 0
            print(f"{tags[item.status]} {_show(item.source)} -> {_show(item.destination)}  "
                  f"{_kb(item.original_size)} -> {_kb(item.output_size)} ({change:+.0f}%){note}")
        else:
            print(f"{tags[item.status]} {_show(item.source)}{note}")

    done = counts["ok"] + counts["kept"]
    prefix = "[DRY RUN] would write" if args.dry_run else "Done:"
    extra = "".join(f"  |  {counts[k]} {k}" for k in ("skipped", "error") if counts[k])
    print(f"\n{prefix} {done} file(s) to {_show(output_dir.resolve())}  |  "
          f"{_kb(total_in)} -> {_kb(total_out)}{extra}")
    return 1 if counts["error"] else 0


# ---------------------------------------------------------------- commands ---

def add_compress(sub) -> None:
    p = sub.add_parser("compress", help="make images smaller", formatter_class=Formatter,
                       description="Compress JPEG/PNG/WebP without making any file bigger.")
    _add_batch_args(p, "compress")
    p.add_argument("--format", choices=["keep", "jpg", "png", "webp"], default="keep",
                   help="output format ('keep' saves bmp/tiff/gif as png)")
    p.add_argument("-q", "--quality", type=int, default=80, help="JPEG/WebP quality 1-100")
    p.add_argument("--target-kb", type=int, help="lower quality until each JPEG/WebP fits this size")
    p.add_argument("--min-quality", type=int, default=40, help="lowest quality --target-kb may use")
    p.add_argument("--max-size", type=int, help="shrink so the longest side is at most this many px")
    p.add_argument("--png-colors", type=int, help="lossy PNG: reduce to this many colours (2-256)")
    p.add_argument("--keep-metadata", action="store_true", help="keep EXIF (camera info, GPS)")
    p.add_argument("--background", type=_hex_color, default=(255, 255, 255),
                   help="colour behind transparency when saving JPEG (hex)")
    p.set_defaults(handler=lambda a: _run_batch(a, "compress", CompressOptions(
        format=a.format, quality=a.quality, min_quality=a.min_quality, target_kb=a.target_kb,
        max_size=a.max_size, png_colors=a.png_colors, keep_metadata=a.keep_metadata,
        background=a.background)))


def add_resize(sub) -> None:
    p = sub.add_parser("resize", help="resize images to a size", formatter_class=Formatter,
                       description="Resize images: contain (fit inside), cover (fill and crop) or stretch.")
    _add_batch_args(p, "resize")
    p.add_argument("--size", type=_size, required=True, help="target WIDTHxHEIGHT, e.g. 1080x1080")
    p.add_argument("--fit", choices=["contain", "cover", "stretch"], default="contain")
    p.add_argument("--upscale", action="store_true", help="allow enlarging smaller images")
    p.add_argument("--format", choices=["jpg", "png", "webp", "tiff", "bmp"],
                   help="output format (default: same as original)")
    p.add_argument("-q", "--quality", type=int, default=85, help="JPEG/WebP quality 1-100")
    p.add_argument("--suffix", default="", help="added to file names, e.g. _1080")
    p.add_argument("--keep-metadata", action="store_true", help="keep EXIF (camera info, GPS)")
    p.set_defaults(handler=lambda a: _run_batch(a, "resize", ResizeOptions(
        width=a.size[0], height=a.size[1], fit=a.fit, upscale=a.upscale, format=a.format,
        quality=a.quality, suffix=a.suffix, keep_metadata=a.keep_metadata)))


def add_gif(sub) -> None:
    p = sub.add_parser("gif", help="resize animated GIFs", formatter_class=Formatter,
                       description="Resize animated GIFs, keeping every frame and its timing.")
    _add_batch_args(p, "gif")
    p.add_argument("--scale", type=float, default=0.5, help="size factor, 0.5 = half")
    p.add_argument("--width", type=int, help="exact width in px (overrides --scale)")
    p.set_defaults(handler=lambda a: _run_batch(a, "gif", GifOptions(scale=a.scale, width=a.width)))


def add_excel(sub) -> None:
    p = sub.add_parser("excel", help="Excel/CSV -> ip,trx_id text", formatter_class=Formatter,
                       description="Convert Excel/CSV sheets into 'ip,trx_id' text lines.")
    _add_batch_args(p, "excel")
    p.add_argument("--ip-col", default="ip_address", help="IP column name")
    p.add_argument("--trx-col", default="trx_id", help="transaction column name")
    p.add_argument("--sheet", help="sheet name or number (default: first sheet)")
    p.add_argument("--no-fix-ip", action="store_true",
                   help="don't repair IPs that lost their dots (192168100200)")
    p.add_argument("--validate-ip", action="store_true", help="drop rows with invalid IPs")
    p.add_argument("--dedup", action="store_true", help="drop duplicate ip,trx rows")
    p.set_defaults(handler=lambda a: _run_batch(a, "excel", ExportOptions(
        ip_column=a.ip_col, trx_column=a.trx_col, sheet=a.sheet, fix_ip=not a.no_fix_ip,
        validate_ip=a.validate_ip, dedup=a.dedup)))


def add_web(sub) -> None:
    settings = Settings.from_env()
    p = sub.add_parser("web", help="open the browser UI", formatter_class=Formatter,
                       description="Run the browser UI on this computer (development server).")
    p.add_argument("--host", default=settings.host, help="address to listen on")
    p.add_argument("--port", type=int, default=settings.port)
    p.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    p.set_defaults(handler=_run_web)


def _run_web(args: argparse.Namespace) -> int:
    from tools_work.web import create_app  # imported here so other commands don't need Flask

    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '') else args.host}:{args.port}"
    print(f"Tools running at {url}  (Ctrl+C to stop)")
    if args.host not in ("127.0.0.1", "localhost"):
        print("Note: for access by other people, use a production server, e.g.\n"
              '  gunicorn -b 0.0.0.0:8000 "tools_work.web:create_app()"')
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    create_app().run(host=args.host, port=args.port, threaded=True)
    return 0


REGISTER = (add_compress, add_resize, add_gif, add_excel, add_web)
