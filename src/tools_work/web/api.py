"""JSON / file API used by the browser UI.

    GET  /api/health          liveness check
    GET  /api/tools           available tools and the file types they accept
    POST /api/tools/<name>    multipart form: "file" + the tool's options -> processed file
                              headers: X-Filename, X-Status (ok|kept), X-Note
"""

from __future__ import annotations

import mimetypes
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import quote

from flask import Blueprint, Response, current_app, jsonify, request

from tools_work import __version__
from tools_work.core.errors import InvalidOptionError
from tools_work.services import tools

from . import forms

bp = Blueprint("api", __name__)
mimetypes.add_type("image/webp", ".webp")


@bp.get("/health")
def health():
    return jsonify(status="ok", version=__version__)


@bp.get("/tools")
def list_tools():
    return jsonify(tools=[
        {"name": t.name, "title": t.title, "accepts": sorted(t.accepts)}
        for t in tools.TOOLS.values()
    ])


@bp.post("/tools/<name>")
def process_file(name: str):
    tool = tools.get_tool(name)  # UnknownToolError -> 404
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise InvalidOptionError("no file received")
    # Keep only the base name; the browser may send a path.
    filename = upload.filename.replace("\\", "/").rsplit("/", 1)[-1]
    tools.check_accepts(tool, filename)         # fail fast, before reading the body
    options = forms.parse_options(tool.name, request.form)
    with _job_slot():
        output = tools.process(tool.name, filename, upload.read(), options)
    return _file_response(output)


@contextmanager
def _job_slot() -> Iterator[None]:
    """Wait for a free processing slot (TOOLS_WORK_MAX_JOBS); other requests stay responsive."""
    slots = current_app.extensions.get("tools_work.jobs")
    if slots is None:
        yield
        return
    with slots:
        yield


def _file_response(output: tools.FileOutput) -> Response:
    mimetype = mimetypes.guess_type(output.filename)[0] or "application/octet-stream"
    resp = Response(output.data, mimetype=mimetype)
    quoted = quote(output.filename)
    resp.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quoted}"
    resp.headers["X-Filename"] = quoted
    resp.headers["X-Status"] = output.status
    resp.headers["X-Note"] = quote(output.note)
    return resp
