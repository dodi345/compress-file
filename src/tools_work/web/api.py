"""JSON / file API used by the browser UI.

    GET  /api/health          liveness check
    GET  /api/tools           available tools and the file types they accept
    POST /api/tools/<name>    multipart form: "file" + the tool's options -> processed file
                              headers: X-Filename, X-Status (ok|kept), X-Note
"""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from tools_work import __version__
from tools_work.services import tools

from . import forms
from .files import file_response, job_slot, received_file

bp = Blueprint("api", __name__)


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
    filename, upload = received_file()
    tools.check_accepts(tool, filename)         # fail fast, before reading the body
    options = forms.parse_options(tool.name, request.form)
    with job_slot():
        output = tools.process(tool.name, filename, upload.read(), options)
    return file_response(output)
