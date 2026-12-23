"""The Alembic environment accepts the same database URLs as the application."""

from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
def test_a_percent_encoded_database_password_does_not_break_migrations(monkeypatch) -> None:
    """Migrations read PG_DATABASE_URL like the app does, so a percent-encoded password must work."""
    from alembic.config import Config

    from alembic import command

    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://nomarr:p%40ss@db:5432/nomarr")
    config = Config(str(_REPO_ROOT / "alembic.ini"))
    # Offline mode renders SQL and runs env.py without connecting to a database.
    command.upgrade(config, "head", sql=True)
    assert config.get_main_option("sqlalchemy.url") == "postgresql+psycopg2://nomarr:p%40ss@db:5432/nomarr"
