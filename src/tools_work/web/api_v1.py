"""REST API for scripts and other apps. Every request needs the header X-API-Key (TOOLS_WORK_API_KEY).

    POST /api/v1/webp    multipart: "file" (image), "quality" 1-100 (default 80),
                         "max_size" longest side in px (optional, never enlarges)
                         -> the image as WebP, always (headers: X-Filename, X-Status, X-Note)

Errors are JSON {"error", "code"}: 401 wrong/missing key, 503 no key configured (API off),
413 file too large, 415 not a supported image (or animated), 422 broken image, 400 bad option.
"""

from __future__ import annotations

import hmac

from flask import Blueprint, abort, current_app, request

from tools_work.services import tools

from . import forms
from .files import file_response, job_slot, received_file

bp = Blueprint("api_v1", __name__)


@bp.before_request
def require_api_key():
    """Runs before the upload is read, so a request without a valid key never costs a full upload."""
    expected = current_app.config.get("API_KEY") or ""
    if not expected:
        abort(503, description="API is not enabled on this server")
    given = request.headers.get("X-API-Key", "")
    if not hmac.compare_digest(given.encode(), expected.encode()):
        abort(401, description="missing or invalid API key")


@bp.post("/webp")
def webp():
    filename, upload = received_file()
    tools.check_accepts(tools.get_tool("compress"), filename)
    options = forms.webp_options(request.form)
    with job_slot():
        output = tools.process("compress", filename, upload.read(), options)
    return file_response(output)
