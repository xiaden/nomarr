"""Root-level conftest for pytest fixtures.

Provides repo-wide contract fixtures for the typed song state-read result.

The *implementation* semantics of ``LibrarySongsDb.list_songs_with_state`` are pinned in
``tests/unit/persistence/api/test_library_db.py`` (typed ``SongStateCandidate`` return shape,
default ordering, ``order_by_activity`` + ``limit``, library-scope ownership filtering,
deterministic ``[]`` on empty/unknown-library) and in ``test_song_failure_safety.py``
(read-only no-write behind the read, ``DatabaseStateError`` propagation, scoped-miss-is-empty).
Those are not importable, so caller-migration tests (which mock the facade and consume
typed results in their own component tests) have no shared way to build a ``SongStateCandidate``
and assert the semantic-invariant contract.

This root conftest (an ancestor of every ``tests/unit/**`` test directory) exposes that
thin, reusable, non-duplicative surface as factory fixtures available repo-wide:

- ``song_state_contract`` — a namespace of the builder/checker helpers (``make_candidate``,
  ``make_song``, ``make_library``, ``assert_candidate_semantic``) plus the canonical named
  exceptions (``DuplicateEntityError``, ``DatabaseStateError``).
- ``make_song_state_candidate`` — a single factory fixture returning just ``make_candidate``.

A caller-migration test consumes them by requesting the fixture:

    def test_consumer(song_state_contract):          # or: def test_consumer(make_song_state_candidate)
        candidate = song_state_contract.make_candidate("music/a.flac", states=("processed",))
        song_state_contract.assert_candidate_semantic(candidate)

This is a test-support builder only — it does **not** ratify or amend the candidate shape;
it constructs the already-shipped dataclass
``SongStateCandidate``. The named-exceptions contract is pinned in the facade contract tests; the
two exception types are surfaced here so caller tests that mock the facade raise the canonical
types without importing them ad hoc.

Note: fixtures previously defined here (good_library_root, bad_library_root,
good_library_paths) were removed earlier as they were unused by any test.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config as AlembicConfig
from characterization.db_guard import require_test_database
from pg_testcontainer import loopback_postgres
from spec_check import (  # noqa: F401  (pytest registers hooks by name from this module)
    pytest_addoption,
    pytest_collection_modifyitems,
    pytest_configure,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alembic import command
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.exceptions import DatabaseStateError, DuplicateEntityError
from nomarr.persistence.db import Database

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable

    MakeCandidate = Callable[..., SongStateCandidate]

# The image's test stage (dockerfile, `--target test`) has the shipped code and
# tests/ but no source checkout. These modules read checkout-only files (research
# and dev scripts) while they are imported, so a marker cannot deselect them;
# they are not collected there. Single tests that need the checkout carry
# @pytest.mark.checkout_only instead.
if not (Path(__file__).resolve().parents[1] / "build_resources").is_dir():
    collect_ignore_glob = [
        "unit/scripts/*",
        "unit/components/ml/segmentation/test_segmentation_comp.py",
    ]


# ---------------------------------------------------------------------------
# Shared real-PostgreSQL fixtures (one container per test session)
# ---------------------------------------------------------------------------
# Every test that needs a database -- repository tests, characterization,
# sabotage and integration -- uses these fixtures, so a session starts at most
# one pgvector container and runs the Alembic migrations once. They are lazy:
# the unit suite never requests them and so never starts Docker.

ALEMBIC_INI = Path(__file__).parent.parent / "alembic.ini"

POSTGRES_USER = "nomarr"
POSTGRES_PASSWORD = "nomarr"
POSTGRES_DB = "nomarr_test"


@pytest.fixture(scope="session")
def postgres_container():
    """Start a PostgreSQL container with pgvector support.

    The container lives for the entire test session to avoid the overhead
    of starting/stopping per test.
    """
    with loopback_postgres(username=POSTGRES_USER, password=POSTGRES_PASSWORD, dbname=POSTGRES_DB) as pg:
        yield pg


@pytest.fixture(scope="session")
def test_db_url(request) -> str:
    """Build the SQLAlchemy URL for the test database.

    Uses psycopg2 (sync driver) for Alembic migrations and Database facade.

    When ``NOMARR_TEST_DATABASE_URL`` is set, that already-running native
    PostgreSQL/pgvector database is used instead of starting a testcontainer.
    This additive fast path lets a workspace with a local pgvector cluster run
    the ``requires_database`` evidence without Docker; CI (no override set)
    still uses the ``pgvector/pgvector:pg17`` testcontainer unchanged.
    """
    override = os.environ.get("NOMARR_TEST_DATABASE_URL")
    if override:
        return require_test_database(override)  # never a live database: fixtures delete everything
    pg = request.getfixturevalue("postgres_container")
    return (
        f"postgresql+psycopg2://{pg.username}:{pg.password}"
        f"@{pg.get_container_host_ip()}:{pg.get_exposed_port(pg.port)}/{pg.dbname}"
    )


@pytest.fixture(scope="session")
def run_alembic_migrations(test_db_url) -> Generator[str]:
    """Run Alembic migrations against the test database.

    Executes once per session after the database is up.
    """
    alembic_cfg = AlembicConfig(str(ALEMBIC_INI))
    alembic_cfg.set_main_option("sqlalchemy.url", test_db_url)
    command.upgrade(alembic_cfg, "head")
    yield test_db_url


@pytest.fixture(scope="session")
def db(run_alembic_migrations) -> Generator[Database]:
    """Create a Database instance connected to the test database.

    The Database instance is shared across all tests in the session.
    Tests should use the seed_data fixture to populate test data.
    """
    database = Database(url=run_alembic_migrations, echo=False, pool_size=2, max_overflow=5)
    yield database
    database.close()


@pytest.fixture(scope="session")
def pg_engine(run_alembic_migrations):
    """Session-scoped synchronous SQLAlchemy engine on the real migrated PostgreSQL.

    The schema comes from the Alembic migrations, so every table (including
    ``embeddings`` with its ``HALFVEC`` column) exists exactly as in production.
    """
    engine = create_engine(run_alembic_migrations, echo=False)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def pg_session(pg_engine):
    """Per-test transactional session on the real PostgreSQL database.

    A connection-bound SAVEPOINT session whose outer transaction rolls back at
    the end of every test, so no test leaves rows behind. Tests must create the
    parent rows their foreign keys need and must not assume sequence values.
    """
    conn = pg_engine.connect()
    conn.begin()
    conn.begin_nested()
    session = Session(bind=conn)
    try:
        yield session
    finally:
        session.close()
        conn.rollback()
        conn.close()


def _make_library(name: str = "Music", root_path: str = "/music") -> LibraryIdentity:
    """Return a ``LibraryIdentity`` for a canonical test library."""
    return LibraryIdentity(
        library_uuid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}\x00{root_path}")),
        name=name,
        root_path=root_path,
    )


def _make_song(
    normalized_path: str = "music/a.flac",
    *,
    path: str | None = None,
    library: LibraryIdentity | None = None,
    **overrides: object,
) -> Song:
    """Build a minimal semantic domain ``Song`` for the typed state-read contract fixtures.

    Exposed as ``song_state_contract.make_song``; ``**overrides`` is a convenience passthrough
    onto the base field dict, not a ratified caller-migration convention.
    """
    lib = library or _make_library()
    base = {
        "path": path or f"{lib.root_path.rstrip('/')}/{normalized_path.lstrip('/')}",
        "normalized_path": normalized_path,
        "file_size": 0,
        "modified_time": 0,
        "duration_seconds": None,
        "chromaprint": None,
        "needs_tagging": False,
        "is_valid": True,
        "tagged": True,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": None,
        "created_at": 0,
    }
    base.update(overrides)
    return Song(**base)  # type: ignore[arg-type]


def _make_candidate(
    normalized_path: str = "music/a.flac",
    *,
    library: LibraryIdentity | None = None,
    path: str | None = None,
    states: Iterable[str] = ("hydrated", "processed"),
) -> SongStateCandidate:
    """Build a typed ``SongStateCandidate``.

    Produces a candidate whose ``identity`` (locator) and ``song`` agree on
    ``normalized_path`` and whose ``states`` is a sorted, unique tuple of state *names*.
    """
    lib = library or _make_library()
    song = _make_song(normalized_path, path=path, library=lib)
    return SongStateCandidate(
        identity=SongIdentity(library=lib, normalized_path=song.normalized_path),
        song=song,
        states=tuple(sorted(set(states))),
    )


def _assert_candidate_semantic(candidate: SongStateCandidate) -> None:
    """Assert a typed state-read candidate obeys the semantic-invariant contract.

    Fails (``AssertionError``) if the candidate (or its ``song``/``identity``) carries a
    generated ``songs.id``/``library_id``, if ``song`` is a raw row/dict shape, or if the
    locator and song disagree on ``normalized_path`` (ADR-047/048).
    """
    assert isinstance(candidate, SongStateCandidate), "state-read result must be SongStateCandidate"
    identity = candidate.identity
    song = candidate.song
    assert isinstance(identity, SongIdentity), "candidate.identity must be a SongIdentity locator"
    assert isinstance(song, Song), "candidate.song must be a semantic Song, never a raw row/dict"
    assert not hasattr(song, "song_id"), "semantic Song must not carry generated songs.id"
    assert not hasattr(song, "library_id"), "semantic Song must not carry integer library_id"
    assert not hasattr(identity, "song_id"), "SongIdentity locator must not carry generated songs.id"
    assert isinstance(identity.library, LibraryIdentity), "locator must carry a LibraryIdentity"
    assert identity.normalized_path == song.normalized_path, "locator and Song must agree on normalized_path"
    assert isinstance(candidate.states, tuple)
    assert all(isinstance(s, str) for s in candidate.states), "states must be state names, never ids"
    assert candidate.states == tuple(sorted(set(candidate.states))), "states must be sorted and unique"


@pytest.fixture(scope="session")
def song_state_contract() -> SimpleNamespace:
    """Repo-wide helper namespace for building/asserting typed song state-read results.

    Available to every ``tests/**`` F/H/K caller-migration test via fixture injection.
    Exposes ``make_candidate``, ``make_song``, ``make_library``, ``assert_candidate_semantic``,
    and the canonical named exceptions ``DuplicateEntityError``/``DatabaseStateError``.
    """
    return SimpleNamespace(
        make_candidate=_make_candidate,
        make_song=_make_song,
        make_library=_make_library,
        assert_candidate_semantic=_assert_candidate_semantic,
        DuplicateEntityError=DuplicateEntityError,
        DatabaseStateError=DatabaseStateError,
    )


@pytest.fixture(scope="session")
def make_song_state_candidate() -> Callable[..., SongStateCandidate]:
    """Factory fixture returning the ``make_candidate`` builder for a typed state-read result."""
    return _make_candidate
