"""Real-PostgreSQL fixtures for the tag-curation persistence lifecycle tests.

These tests prove that public tag identity is the natural, complete
``(namespace, name, value)`` TagRef (never the storage primary key), and that
this identity stays stable across pagination, fresh Database/connection
sessions (simulated restart/reload), concurrent writers, and atomic
duplicate-safe relinking — all against a *real migrated PostgreSQL*.

This subdirectory is part of the ``tests/characterization/`` tree so it is
executed by the ``database-tests`` CI job (``pytest tests/characterization/
tests/sabotage/... -m requires_database``). Each test is marked
``requires_database`` plus a ``unit``/``integration`` type marker.

It uses the session's shared PostgreSQL server (``test_db_url`` in
``tests/conftest.py``: one container per session, or the server named by
``NOMARR_TEST_DATABASE_URL``) but its **own database** on that server
(``<shared name>_curation_test``), migrated separately, so this suite is fully
data-isolated from the sibling tests that share the main test database while
no second container is started.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from alembic import command
from characterization.db_guard import require_test_database
from nomarr.persistence.db import Database

if TYPE_CHECKING:
    from collections.abc import Generator


def _migrate(url: str) -> None:
    """Apply Alembic ``head`` so all natural-key constraints exist."""
    cfg = AlembicConfig(str(Path("alembic.ini")))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def _wipe(db: Database) -> None:
    """Reset song/tag/library state so every test starts from an empty schema.

    Mirrors the characterization ``_cleanup_seed_data`` teardown order (children
    before parents, then orphaned-tag cleanup) so no FK or residue survives a
    test run.
    """
    db.app.truncate_song_state_edges()
    db.library.admin_truncate_song_tag_assignments()
    db.library.admin_truncate_tags()
    db.library.truncate_songs()
    for lib in list(db.library.list_libraries()):
        db.library.remove_library(lib)
    db.library.admin_cleanup_orphaned_tags()


@pytest.fixture(scope="session")
def curation_db_url(test_db_url: str) -> Generator[str]:
    """URL of a dedicated, disposable database on the shared test PostgreSQL server."""
    base = make_url(test_db_url)
    name = f"{base.database}_curation_test"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{name}"'))
        url = base.set(database=name).render_as_string(hide_password=False)
        yield require_test_database(url)
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def curation_db(curation_db_url: str) -> Generator[Database]:
    """Session Database facade on the migrated PostgreSQL."""
    _migrate(curation_db_url)
    db = Database(url=curation_db_url)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _curation_clean(curation_db: Database) -> Generator[None]:
    """Empty the schema before and after each test in this directory."""
    _wipe(curation_db)
    yield
    _wipe(curation_db)
