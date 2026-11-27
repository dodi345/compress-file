"""Command-line interface: `tools-work <command> ...`.

    tools-work compress photos --format webp --max-size 1920
    tools-work resize photos --size 1080x1080 --fit cover
    tools-work gif animation.gif --scale 0.5
    tools-work excel ip_address.xlsx --dedup
    tools-work web

Only parses arguments and prints results; the work happens in tools_work.services.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from tools_work import __version__
from tools_work.core.errors import ToolError

from . import commands


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tools-work",
        description="Image and data tools: compress, resize, animated GIF, Excel -> TXT.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for register in commands.REGISTER:
        register(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except ToolError as e:  # bad input: show the message, no traceback
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
