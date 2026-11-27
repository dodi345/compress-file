"""WSGI entry point for production servers:

    gunicorn "tools_work.web.wsgi:app"

Settings come from environment variables (see tools_work.config), read once at startup.
"""

from __future__ import annotations

from . import create_app

app = create_app()
