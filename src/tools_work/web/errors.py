"""Map errors to HTTP responses in one place.

API errors are JSON: {"error": "<message for the user>", "code": "<machine-readable>"}.
"""

from __future__ import annotations

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from tools_work.core.errors import (
    ColumnNotFoundError,
    InvalidFileError,
    InvalidOptionError,
    ToolError,
    UnsupportedFileError,
)
from tools_work.services.tools import UnknownToolError

# most specific first
_STATUS: list[tuple[type[ToolError], int, str]] = [
    (UnknownToolError, 404, "unknown_tool"),
    (UnsupportedFileError, 415, "unsupported_file"),
    (InvalidFileError, 422, "invalid_file"),
    (ColumnNotFoundError, 400, "column_not_found"),
    (InvalidOptionError, 400, "invalid_option"),
    (ToolError, 400, "bad_request"),
]


def register(app: Flask) -> None:
    @app.errorhandler(ToolError)
    def tool_error(e: ToolError):
        status, code = next((s, c) for cls, s, c in _STATUS if isinstance(e, cls))
        return jsonify(error=str(e), code=code), status

    @app.errorhandler(HTTPException)
    def http_error(e: HTTPException):
        if not request.path.startswith("/api/"):
            return e  # normal HTML error page
        if e.code == 413:
            limit = (app.config.get("MAX_CONTENT_LENGTH") or 0) // (1024 * 1024)
            return jsonify(error=f"file is larger than {limit} MB", code="too_large"), 413
        return jsonify(error=e.description, code=(e.name or "error").lower().replace(" ", "_")), e.code

    @app.errorhandler(Exception)
    def unexpected(e: Exception):
        # A bug, not bad input: log the details, don't leak them to the browser.
        app.logger.exception("unhandled error on %s", request.path)
        return jsonify(error="something went wrong while processing the file", code="internal"), 500
