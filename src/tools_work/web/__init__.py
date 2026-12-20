"""Web interface: Flask app serving the browser UI and a JSON/file API.

Production:  gunicorn "tools_work.web:create_app()"
Development: tools-work web
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import Any

from flask import Flask

from tools_work.config import Settings

from . import api, api_v1, errors, views


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Application factory. `overrides` lets tests change config (e.g. MAX_CONTENT_LENGTH)."""
    settings = Settings.from_env()
    app = Flask(__name__)  # templates/ and static/ live next to this file
    app.config.update(
        MAX_CONTENT_LENGTH=settings.max_upload_mb * 1024 * 1024,
        MAX_JOBS=settings.max_jobs,
        API_KEY=settings.api_key,
        JSON_SORT_KEYS=False,
    )
    if overrides:
        app.config.update(overrides)
    # Limit how many files are processed at once (RAM); 0 = no limit. Used by api.process_file.
    max_jobs = app.config["MAX_JOBS"]
    app.extensions["tools_work.jobs"] = threading.BoundedSemaphore(max_jobs) if max_jobs > 0 else None

    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp, url_prefix="/api")
    app.register_blueprint(api_v1.bp, url_prefix="/api/v1")
    errors.register(app)
    return app
