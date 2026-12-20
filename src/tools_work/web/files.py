"""Upload and file-response helpers shared by the browser API (/api) and the REST API (/api/v1)."""

from __future__ import annotations

import mimetypes
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import quote

from flask import Response, current_app, request
from werkzeug.datastructures import FileStorage

from tools_work.core.errors import InvalidOptionError
from tools_work.services import tools

mimetypes.add_type("image/webp", ".webp")


def received_file() -> tuple[str, FileStorage]:
    """The uploaded "file" field and its base name (the client may send a path)."""
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise InvalidOptionError("no file received")
    return upload.filename.replace("\\", "/").rsplit("/", 1)[-1], upload


@contextmanager
def job_slot() -> Iterator[None]:
    """Wait for a free processing slot (TOOLS_WORK_MAX_JOBS); other requests stay responsive."""
    slots = current_app.extensions.get("tools_work.jobs")
    if slots is None:
        yield
        return
    with slots:
        yield


def file_response(output: tools.FileOutput) -> Response:
    mimetype = mimetypes.guess_type(output.filename)[0] or "application/octet-stream"
    resp = Response(output.data, mimetype=mimetype)
    quoted = quote(output.filename)
    resp.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quoted}"
    resp.headers["X-Filename"] = quoted
    resp.headers["X-Status"] = output.status
    resp.headers["X-Note"] = quote(output.note)
    return resp
