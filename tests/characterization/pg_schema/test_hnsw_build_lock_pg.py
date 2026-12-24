"""Two sessions that build the same backbone's HNSW index at once both finish, on a real PostgreSQL."""

from __future__ import annotations

import threading
import time

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.helpers.time_helper import internal_s
from nomarr.persistence.database.vector_repo import VectorRepo, _hnsw_index_name

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

BACKBONE = "hnswlock"
WAIT_SECONDS = 60.0
# Longer than PostgreSQL's default deadlock_timeout (1 s): a deadlock between the two builders is found by then.
DEADLOCK_GRACE_SECONDS = 3.0


def _wait_for(pg_engine, query: str, what: str) -> None:
    deadline = internal_s().value + WAIT_SECONDS
    while internal_s().value < deadline:
        with pg_engine.connect() as connection:
            if connection.execute(text(query)).scalar():
                return
        time.sleep(0.1)
    pytest.fail(f"timed out waiting for {what}")


@pytest.mark.spec("20261224-111040-index-builds-for-one-sound-model-wait-for-each-other")
@pytest.mark.proves("Two builds of the index of one sound model run one after the other: they do not deadlock")
def test_a_second_builder_waits_without_deadlocking_the_first_sessions_concurrent_build(
    db, seed_data, pg_engine
) -> None:
    """The second caller is waiting while the first's CREATE INDEX CONCURRENTLY runs; both end without error."""
    name = _hnsw_index_name(BACKBONE)
    for number, song in enumerate(seed_data["song_identities"]):
        vector = tuple(float(number + 1 + i % 3) for i in range(16))
        db.ml.replace_song_backbone_vector(song, BACKBONE, BackboneVectorWrite(vector=vector, model_suite_hash="t"))
    with pg_engine.begin() as connection:
        connection.execute(text("UPDATE embeddings SET tier = 'cold' WHERE backbone_id = :b"), {"b": BACKBONE})
        connection.execute(text(f'DROP INDEX IF EXISTS "{name}"'))

    errors: list[BaseException] = []
    sessions: list[Session] = []

    def build() -> None:
        session = Session(bind=pg_engine)
        sessions.append(session)
        try:
            VectorRepo(session).ensure_cold_hnsw_index(BACKBONE)  # type: ignore[arg-type]
        except BaseException as error:  # reported by the test thread
            errors.append(error)
        finally:
            session.close()

    # A third session's open write transaction on embeddings keeps the first build's CONCURRENTLY phases waiting.
    holder = pg_engine.connect()
    holder_tx = holder.begin()
    holder.execute(text("UPDATE embeddings SET updated_at = updated_at WHERE backbone_id = :b"), {"b": BACKBONE})
    first = threading.Thread(target=build, name="builder-1")
    second = threading.Thread(target=build, name="builder-2")
    try:
        first.start()
        _wait_for(
            pg_engine,
            "SELECT count(*) > 0 FROM pg_stat_activity WHERE query ILIKE 'CREATE INDEX CONCURRENTLY%' "
            "AND wait_event_type IS NOT NULL AND state = 'active'",
            "the first build's CREATE INDEX CONCURRENTLY to be waiting",
        )
        second.start()
        _wait_for(
            pg_engine,
            "SELECT count(*) > 0 FROM pg_stat_activity WHERE query ILIKE 'SELECT pg_%advisory_lock(%' "
            "AND pid <> pg_backend_pid()",
            "the second caller to ask for the build lock",
        )
        time.sleep(DEADLOCK_GRACE_SECONDS)
        assert second.is_alive(), "the second caller must still be waiting for the first build"
    finally:
        holder_tx.rollback()
        holder.close()
    first.join(WAIT_SECONDS)
    second.join(WAIT_SECONDS)
    assert not first.is_alive()
    assert not second.is_alive()
    assert errors == []
    with pg_engine.connect() as connection:
        valid = connection.execute(
            text("SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = :n"),
            {"n": name},
        ).scalar()
    assert valid is True
