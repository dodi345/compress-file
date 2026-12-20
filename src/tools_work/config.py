"""Settings, read from environment variables so deployments need no code changes.

    TOOLS_WORK_MAX_UPLOAD_MB   largest file the web UI accepts (default 100)
    TOOLS_WORK_MAX_JOBS        files the web server processes at the same time; more requests wait
                               (default 0 = no limit). A 12 MP photo can need ~350 MB RAM while it is
                               processed, so a small server should use 1.
    TOOLS_WORK_HOST            web server address (default 127.0.0.1 = this computer only)
    TOOLS_WORK_PORT            web server port (default 8000)
    TOOLS_WORK_API_KEY         key for the REST API (/api/v1, header X-API-Key); empty = REST API off
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        raise SystemExit(f"{name} must be a whole number, got {raw!r}") from None


@dataclass(frozen=True)
class Settings:
    max_upload_mb: int = 100
    max_jobs: int = 0
    host: str = "127.0.0.1"
    port: int = 8000
    api_key: str = ""

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            max_upload_mb=_env_int("TOOLS_WORK_MAX_UPLOAD_MB", cls.max_upload_mb),
            max_jobs=_env_int("TOOLS_WORK_MAX_JOBS", cls.max_jobs),
            host=os.environ.get("TOOLS_WORK_HOST", cls.host),
            port=_env_int("TOOLS_WORK_PORT", cls.port),
            api_key=os.environ.get("TOOLS_WORK_API_KEY", "").strip(),
        )
