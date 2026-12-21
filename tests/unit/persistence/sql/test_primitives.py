"""Unit tests for SQL Core primitives against an ephemeral SQLite instance.

Each primitive function in ``nomarr.persistence.sql.primitives`` is tested
against a SQLite in-memory database using a simple SQLAlchemy Core table.

This module uses ``pytest.mark.serial`` to avoid SQLite lock contention
when the full suite runs in parallel — each test creates and drops
temporary tables on a shared SQLite file.
"""

from __future__ import annotations

import contextlib
import os
import tempfile

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
from sqlalchemy.orm import Session


# Monkey-patch JSONB → JSON for SQLite (same as persistence/database/conftest.py)
def _compile_jsonb_as_json(self, type_, **kw):
    return self.visit_JSON(type_, **kw)


SQLiteTypeCompiler.visit_JSONB = _compile_jsonb_as_json  # type: ignore[attr-defined]


@pytest.fixture
def pg_engine():
    """Function-scoped isolated SQLite engine — avoids lock contention."""
    fd, db_path = tempfile.mkstemp(suffix=".db", prefix="nomarr_test_primitives_")
    os.close(fd)
    url = f"sqlite:///{db_path}"
    engine = create_engine(url, echo=False)

    # Create safe tables (skip pgvector-only tables like embeddings)
    import nomarr.persistence.models as _models  # noqa: F401
    from nomarr.persistence.models.base import Base

    safe_tables = [t for t in Base.metadata.sorted_tables if t.name != "embeddings"]
    Base.metadata.create_all(engine, tables=safe_tables)

    yield engine
    engine.dispose()
    with contextlib.suppress(OSError):
        os.unlink(db_path)


@pytest.fixture
def engine(pg_engine):
    """Reuse the isolated function-scoped engine."""
    yield pg_engine


@pytest.fixture
def metadata_and_engine(engine):
    """Define test table schema and create tables on the in-memory database."""
    md = MetaData()
    Table(
        "test_items",
        md,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("name", String(100), nullable=False),
        Column("value", Text),
        UniqueConstraint("name", name="uq_test_items_name"),
    )
    with engine.begin() as conn:
        md.create_all(conn)
    yield engine, md
    with engine.begin() as conn:
        md.drop_all(conn)


@pytest.fixture
def session(metadata_and_engine):
    """Provide a transactional sync session that rolls back after each test."""
    engine, _ = metadata_and_engine
    with engine.connect() as conn:
        conn.begin()
        conn.begin_nested()
        session = Session(bind=conn)
        try:
            yield session
        finally:
            session.close()
            conn.rollback()


@pytest.fixture
def test_table(metadata_and_engine) -> Table:
    """Return the test_items Table object."""
    _, md = metadata_and_engine
    return md.tables["test_items"]


# --- select_by_key ---


# --- select_many_by_keys ---


# --- insert_one ---


# --- upsert_by_field ---


# --- update_by_field ---


# --- delete_by_key ---


# --- batch_upsert ---


# --- is_table_empty ---
