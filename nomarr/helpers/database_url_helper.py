"""Where Nomarr's PostgreSQL connection string comes from.

The server gets ``PG_DATABASE_URL`` from its entrypoint, which copies the
Compose secret into the environment of the main process only. A command run
with ``docker exec`` (the ``nom`` CLI) does not see it, so the secret file is
read directly. The localhost URL is the development default.
"""

from __future__ import annotations

import os
from pathlib import Path

LOCAL_DATABASE_URL = "postgresql+psycopg2://nomarr:nomarr@localhost:5432/nomarr"
SECRET_FILE = Path("/run/secrets/PG_DATABASE_URL")


def database_url() -> str:
    """``PG_DATABASE_URL`` from the environment, else the Compose secret file, else the local default."""
    url = os.environ.get("PG_DATABASE_URL")
    if url:
        return url
    try:
        url = SECRET_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        url = ""
    return url or LOCAL_DATABASE_URL
