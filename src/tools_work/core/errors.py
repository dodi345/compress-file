"""Domain errors.

Every ToolError is an *expected* problem with the user's input; its message is
written for the user and shown as-is by the CLI and the web API. Anything else
that escapes is a bug and is logged as such.
"""

from __future__ import annotations


class ToolError(Exception):
    """Base class for problems the user can fix."""


class InvalidOptionError(ToolError):
    """An option value is missing, out of range, or not allowed."""


class UnsupportedFileError(ToolError):
    """The file type can't be processed by the chosen tool."""


class InvalidFileError(ToolError):
    """The file is corrupt, isn't what its extension says, or is too large to open."""


class ColumnNotFoundError(ToolError):
    """A required spreadsheet column doesn't exist."""


def check_range(label: str, value: float | None, low: float, high: float) -> None:
    """Raise InvalidOptionError unless low <= value <= high (None is allowed)."""
    if value is None:
        return
    if not low <= value <= high:
        raise InvalidOptionError(f"{label} must be between {low:g} and {high:g}")
