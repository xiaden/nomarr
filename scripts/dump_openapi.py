"""Write the API's OpenAPI schema to ui/openapi.json for type generation.

Run: .venv/bin/python scripts/dump_openapi.py && npm run api:types --prefix ui
Importing the app needs no database; a placeholder URL satisfies the env check.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")

from nomarr.interfaces.api.api_app import api_app  # noqa: E402

out = Path(__file__).resolve().parents[1] / "ui" / "openapi.json"
out.write_text(json.dumps(api_app.openapi(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
print(f"wrote {out}")
