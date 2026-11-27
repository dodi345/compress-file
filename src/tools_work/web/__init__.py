"""Web interface: Flask app serving the browser UI and a JSON/file API.

Production:  gunicorn "tools_work.web:create_app()"
Development: tools-work web
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from flask import Flask

from tools_work.config import Settings

from . import api, errors, views


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Application factory. `overrides` lets tests change config (e.g. MAX_CONTENT_LENGTH)."""
    settings = Settings.from_env()
    app = Flask(__name__)  # templates/ and static/ live next to this file
    app.config.update(
        MAX_CONTENT_LENGTH=settings.max_upload_mb * 1024 * 1024,
        JSON_SORT_KEYS=False,
    )
    if overrides:
        app.config.update(overrides)

    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp, url_prefix="/api")
    errors.register(app)
    return app
