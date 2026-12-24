"""Embeddings of different sizes share one table, each backbone with its own HNSW index."""

from __future__ import annotations

import pytest
from sqlalchemy import event, text

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
@pytest.mark.parametrize(
    ("backbone", "vectors"),
    [
        ("bb_wide", [[1.0, 0.0, 0.0, 0.0], [0.9, 0.1, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]),
        ("bb_narrow", [[1.0, 0.0], [0.8, 0.2], [0.0, 1.0]]),
    ],
)
@pytest.mark.proves("PostgreSQL vector searches constrain by backbone")
def test_each_backbone_stores_its_own_size_and_searches_by_cosine(db, seed_data, backbone, vectors) -> None:
    """effnet (1280-dim) and musicnn (200-dim) embeddings are stored together."""
    repo = db._vector_repo
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]]
    try:
        for song_id, vector in zip(song_ids, vectors, strict=True):
            repo.insert_embedding(song_id, backbone, "model", vector)
        assert repo.drain_hot_to_cold(backbone) == 3

        assert repo.has_cold_hnsw_index(backbone)
        nearest = repo.find_nearest(vectors[0], backbone, limit=3)
        assert [result["song_id"] for result in nearest] == song_ids
        assert nearest[0]["score"] == pytest.approx(1.0, abs=1e-3)
    finally:
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = :b"), {"b": backbone})
        db._scoped.commit()


@pytest.mark.spec("20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks")
@pytest.mark.proves("Promotion moves them to the cold tier in chunks of VECTOR_DRAIN_BATCH")
def test_a_drain_moves_its_rows_in_chunks_each_its_own_statement(db, seed_data) -> None:
    """One UPDATE over 25,809 hot effnet rows hits the 30 s statement timeout.

    Turning a row cold inserts it into the HNSW index (~4 ms per effnet row), so a
    backlog must move in chunks small enough for each statement to finish.
    """
    repo = db._vector_repo
    engine = db._scoped.get_bind()
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]][:3]
    updated: list[int] = []

    def count_updates(_conn, cursor, statement, *_args) -> None:
        if statement.lstrip().upper().startswith("UPDATE EMBEDDINGS"):
            updated.append(cursor.rowcount)

    event.listen(engine, "after_cursor_execute", count_updates)
    try:
        for i, song_id in enumerate(song_ids):
            repo.insert_embedding(song_id, "bb_chunked", "model", [1.0, float(i)])
        assert repo.drain_hot_to_cold("bb_chunked", chunk=2) == 3
        assert updated == [2, 1]
        stats = repo.get_embedding_stats("bb_chunked")
        assert (stats["hot_count"], stats["cold_count"]) == (0, 3)
    finally:
        event.remove(engine, "after_cursor_execute", count_updates)
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = 'bb_chunked'"))
        db._scoped.execute(text("DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_bb_chunked"))
        db._scoped.commit()


@pytest.mark.spec("20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an")
@pytest.mark.proves("runs on its own autocommit connection with statement_timeout = 0")
def test_an_index_rebuild_runs_with_the_statement_timeout_off(db, seed_data) -> None:
    """Building the effnet index of a large library takes longer than the 30 s statement timeout.

    The engine sets a 30 s statement timeout on every connection; the REINDEX must
    run on a connection that turned it off first.
    """
    repo = db._vector_repo
    engine = db._scoped.get_bind()
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]][:2]
    timeout_off: set[int] = set()
    reindexed_on: list[bool] = []

    def watch(conn, _cursor, statement, *_args) -> None:
        sql = statement.strip().upper()
        if sql == "SET STATEMENT_TIMEOUT = 0":
            timeout_off.add(id(conn.connection.dbapi_connection))
        elif sql.startswith("REINDEX INDEX CONCURRENTLY"):
            reindexed_on.append(id(conn.connection.dbapi_connection) in timeout_off)

    try:
        for i, song_id in enumerate(song_ids):
            repo.insert_embedding(song_id, "bb_rebuild", "model", [1.0, float(i)])
        repo.drain_hot_to_cold("bb_rebuild")
        assert repo.has_cold_hnsw_index("bb_rebuild")
        event.listen(engine, "before_cursor_execute", watch)
        repo.rebuild_cold_hnsw_index("bb_rebuild")
        assert reindexed_on == [True]
    finally:
        event.remove(engine, "before_cursor_execute", watch)
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = 'bb_rebuild'"))
        db._scoped.execute(text("DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_bb_rebuild"))
        db._scoped.commit()


@pytest.mark.spec("20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an")
@pytest.mark.proves("runs on its own autocommit connection")
def test_a_rebuild_leaves_no_pooled_connection_without_the_engine_timeout(db, seed_data) -> None:
    """The build's own settings must not reach the later requests that reuse its connection."""
    repo = db._vector_repo
    engine = db._scoped.get_bind()
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]][:2]
    try:
        for i, song_id in enumerate(song_ids):
            repo.insert_embedding(song_id, "bb_pooled", "model", [1.0, float(i)])
        repo.drain_hot_to_cold("bb_pooled")
        repo.rebuild_cold_hnsw_index("bb_pooled")
        held = [engine.connect() for _ in range(engine.pool.checkedin() + 1)]
        try:
            settings = {c.execute(text("SHOW statement_timeout")).scalar() for c in held}
            memory = {c.execute(text("SHOW maintenance_work_mem")).scalar() for c in held}
        finally:
            for conn in held:
                conn.close()
        assert settings == {"30s"}
        assert "2GB" not in memory
    finally:
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = 'bb_pooled'"))
        db._scoped.execute(text("DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_bb_pooled"))
        db._scoped.commit()


@pytest.mark.spec("20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an")
@pytest.mark.proves("the rebuild drops such copies before it starts and again if it fails")
def test_a_rebuild_drops_the_invalid_copy_an_interrupted_rebuild_left(db, seed_data) -> None:
    """A failed rebuild leaves an invalid ``ix_embeddings_cold_hnsw_effnet_ccnew`` behind (164 MB on a large library)."""
    repo = db._vector_repo
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]][:2]
    leftover = "ix_embeddings_cold_hnsw_bb_leftover_ccnew"
    engine = db._scoped.get_bind()
    try:
        for song_id in song_ids:
            repo.insert_embedding(song_id, "bb_leftover", "model", [1.0, 0.0])
        repo.drain_hot_to_cold("bb_leftover")
        # A concurrent build that fails part-way leaves an invalid index, the same state an
        # interrupted REINDEX CONCURRENTLY leaves its _ccnew copy in.
        with (
            engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection,
            pytest.raises(Exception, match="could not create unique index"),
        ):
            connection.execute(
                text(
                    f"CREATE UNIQUE INDEX CONCURRENTLY {leftover} ON embeddings (backbone_id) "
                    "WHERE backbone_id = 'bb_leftover'"
                )
            )
        invalid = "SELECT count(*) FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = :n"
        assert db._scoped.execute(text(invalid), {"n": leftover}).scalar() == 1
        db._scoped.commit()

        repo.rebuild_cold_hnsw_index("bb_leftover")

        assert db._scoped.execute(text(invalid), {"n": leftover}).scalar() == 0
        assert repo.has_cold_hnsw_index("bb_leftover")
    finally:
        db._scoped.rollback()
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = 'bb_leftover'"))
        db._scoped.execute(text(f"DROP INDEX IF EXISTS {leftover}"))
        db._scoped.execute(text("DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_bb_leftover"))
        db._scoped.commit()
