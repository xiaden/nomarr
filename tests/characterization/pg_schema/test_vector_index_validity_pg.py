"""A drain leaves a VALID cold index whenever the backbone has cold rows, and idle promotion finds one that lacks it."""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import text

from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

INDEX = "ix_embeddings_cold_hnsw_vibe"


def _unit(seed: int) -> tuple[float, ...]:
    vector = np.random.default_rng(seed).normal(size=512)
    return tuple(float(x) for x in vector / np.linalg.norm(vector))


def _make_cold(db, seed_data) -> None:
    for number, song in enumerate(seed_data["song_identities"]):
        db.ml.replace_song_backbone_vector(
            song, "vibe", BackboneVectorWrite(vector=_unit(40 + number), model_suite_hash="vibe:idx")
        )
    db.ml.index_backbone_embeddings("vibe")
    assert db.ml.has_vector_index("vibe")


def _index_state(pg_engine) -> bool | None:
    with pg_engine.connect() as connection:
        row = connection.execute(
            text("SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = :n"),
            {"n": INDEX},
        ).first()
    return None if row is None else bool(row[0])


@pytest.fixture
def _clean_vibe(pg_engine):
    yield
    with pg_engine.begin() as connection:
        connection.execute(text("DELETE FROM embeddings WHERE backbone_id = 'vibe'"))


@pytest.mark.spec("20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an")
@pytest.mark.proves("such copies are dropped before a build and after a failed one")
@pytest.mark.usefixtures("_clean_vibe")
def test_a_drain_replaces_an_invalid_index_left_by_an_interrupted_concurrent_build(db, seed_data, pg_engine) -> None:
    """``CREATE INDEX CONCURRENTLY IF NOT EXISTS`` skips an invalid index; the drain drops it and builds a valid one."""
    _make_cold(db, seed_data)
    with pg_engine.begin() as connection:
        connection.execute(
            text("UPDATE pg_index SET indisvalid = false WHERE indexrelid = CAST(:n AS regclass)"), {"n": INDEX}
        )
    assert _index_state(pg_engine) is False
    assert not db.ml.has_vector_index("vibe")
    db.ml.index_backbone_embeddings("vibe")
    assert _index_state(pg_engine) is True
    assert db.ml.has_vector_index("vibe")


@pytest.mark.spec("20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an")
@pytest.mark.proves("Two builds of the index of one sound model run one after the other")
@pytest.mark.usefixtures("_clean_vibe")
def test_a_drain_waits_for_a_live_build_and_does_not_drop_the_index_it_finishes(db, seed_data, pg_engine) -> None:
    """A build in progress looks invalid: a second drain waits for the build's lock, then finds a valid index and leaves it."""
    import threading

    _make_cold(db, seed_data)
    oid_sql = text("SELECT CAST(:n AS regclass)::oid")
    with pg_engine.connect() as connection:
        oid = connection.execute(oid_sql, {"n": INDEX}).scalar()
    builder = pg_engine.connect()
    builder.execute(text("SELECT pg_advisory_lock(hashtext(:n))"), {"n": INDEX})  # a build in progress holds this
    with pg_engine.begin() as connection:
        connection.execute(
            text("UPDATE pg_index SET indisvalid = false WHERE indexrelid = CAST(:n AS regclass)"), {"n": INDEX}
        )
    second = threading.Thread(target=db.ml.index_backbone_embeddings, args=("vibe",))
    second.start()
    second.join(1.5)
    still_waiting = second.is_alive()
    with pg_engine.begin() as connection:  # the live build finishes
        connection.execute(
            text("UPDATE pg_index SET indisvalid = true WHERE indexrelid = CAST(:n AS regclass)"), {"n": INDEX}
        )
    builder.execute(text("SELECT pg_advisory_unlock(hashtext(:n))"), {"n": INDEX})
    builder.close()
    second.join(30)
    assert still_waiting
    with pg_engine.connect() as connection:
        assert connection.execute(oid_sql, {"n": INDEX}).scalar() == oid  # the finished index was not dropped
    assert _index_state(pg_engine) is True
