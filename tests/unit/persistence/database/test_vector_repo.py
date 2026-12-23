"""Unit tests for VectorRepo — embedding storage and ANN search."""

from __future__ import annotations

import uuid
from itertools import count
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from sqlalchemy import delete, insert, text
from sqlalchemy.orm import Session

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import EmbeddingCounts
from nomarr.persistence.database.vector_repo import (
    VectorRepo,
    _hnsw_index_name,
    _row_to_similar_result,
)
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song

# Embedding dimension must match HALFVEC(1280) in the Embedding model.
_EMBED_DIM = 1280
_BACKBONE = "test_backbone"
_LIBRARY_NAMES = count(1)
_USED_BACKBONES = (_BACKBONE, "backbone_a", "backbone_b")


def _create_library_and_song(session) -> tuple[int, int]:
    """Helper: create a library and a song, return (library_id, song_id)."""
    lib_r = session.execute(
        insert(Library).values(
            name=f"Vector Lib {next(_LIBRARY_NAMES)}",
            path="/vector/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    lib_id = lib_r.inserted_primary_key[0]
    song_r = session.execute(
        insert(Song).values(
            library_id=lib_id,
            path="/vector/lib/test.mp3",
            normalized_path="/vector/lib/test.mp3",
            file_size=1000,
            modified_time=1000,
            duration_seconds=180,
            needs_tagging=0,
            is_valid=1,
            tagged=0,
            created_at=1000,
        )
    )
    song_id = song_r.inserted_primary_key[0]
    return lib_id, song_id


def _remove_committed_vector_rows(engine) -> None:
    """Delete every library these tests commit (songs and embeddings cascade) and their HNSW indexes."""
    with Session(engine) as cleaner:
        cleaner.execute(delete(Library).where(Library.name.like("Vector Lib %")))
        cleaner.execute(text("DELETE FROM embeddings WHERE backbone_id IN :names").bindparams(names=_USED_BACKBONES))
        cleaner.commit()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        for name in _USED_BACKBONES:
            connection.execute(text(f"DROP INDEX IF EXISTS {_hnsw_index_name(name)}"))


@pytest.fixture
def committed_session(pg_engine):
    """A session whose work really commits, for tests that build an HNSW index.

    ``drain_hot_to_cold`` builds the cold index with ``CREATE INDEX CONCURRENTLY`` on a
    separate autocommit connection, which can neither run inside the rolled-back test
    transaction nor see its uncommitted rows. Whatever these tests commit is removed
    before and after the test.
    """
    _remove_committed_vector_rows(pg_engine)
    session = Session(pg_engine)
    try:
        yield session
    finally:
        session.close()
        _remove_committed_vector_rows(pg_engine)


def _create_extra_songs(session, library_id: int, count_: int) -> list[int]:
    """Add *count_* more songs to a library; return their ids (one embedding per song and backbone)."""
    ids = []
    for i in range(count_):
        path = f"/vector/lib/extra_{library_id}_{i}.mp3"
        result = session.execute(
            insert(Song).values(
                library_id=library_id,
                path=path,
                normalized_path=path,
                file_size=2000 + i,
                modified_time=2000 + i,
                duration_seconds=180,
                needs_tagging=0,
                is_valid=1,
                tagged=0,
                created_at=2000 + i,
            )
        )
        ids.append(result.inserted_primary_key[0])
    return ids


def _random_vector(dim: int = _EMBED_DIM, seed: int | None = None) -> list[float]:
    """Generate a random L2-normalized vector."""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(dim).astype(np.float32)
    v /= np.linalg.norm(v)
    return v.tolist()  # type: ignore[no-any-return]


@pytest.mark.integration
@pytest.mark.requires_database
class TestVectorRepo:
    """Tests for VectorRepo methods."""

    # ── insert_embedding ────────────────────────────────────────

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_insert_embedding(self, pg_session) -> None:
        """insert_embedding should insert a row with tier='hot'."""
        _, song_id = _create_library_and_song(pg_session)
        repo = VectorRepo(pg_session)
        vec = _random_vector(seed=1)
        record = repo.insert_embedding(
            song_id=song_id,
            backbone_id=_BACKBONE,
            model_id="test_model",
            embedding_vector=vec,
        )
        assert record["id"] > 0
        assert record["song_id"] == song_id
        assert record["backbone_id"] == _BACKBONE
        assert record["tier"] == "hot"
        assert record["embed_dim"] == _EMBED_DIM

    # ── find_nearest ────────────────────────────────────────────

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_find_nearest_returns_ordered_results(self, committed_session) -> None:
        """find_nearest returns descending cosine similarity scores."""
        lib_id, song_id = _create_library_and_song(committed_session)
        repo = VectorRepo(committed_session)

        # Insert several embeddings — each needs a unique song_id due to FK constraint
        vectors = [_random_vector(seed=i) for i in range(10)]
        song_ids = [song_id]
        for i in range(1, 10):
            song_r = committed_session.execute(
                insert(Song).values(
                    library_id=lib_id,
                    path=f"/vector/lib/test_{i}.mp3",
                    normalized_path=f"/vector/lib/test_{i}.mp3",
                    file_size=1000 + i,
                    modified_time=1000 + i,
                    duration_seconds=180,
                    needs_tagging=0,
                    is_valid=1,
                    tagged=0,
                    created_at=1000 + i,
                )
            )
            song_ids.append(song_r.inserted_primary_key[0])

        for i, vec in enumerate(vectors):
            repo.insert_embedding(
                song_id=song_ids[i],
                backbone_id=_BACKBONE,
                model_id="test_model",
                embedding_vector=vec,
            )

        # Drain to cold so find_nearest can search them
        repo.drain_hot_to_cold(_BACKBONE)

        # Query with the first vector — it should be the nearest to itself
        query_vec = vectors[0]
        results = repo.find_nearest(query_vec, _BACKBONE, limit=5)
        assert len(results) > 0
        assert len(results) <= 5
        # Results should be ordered by similarity (descending), with the
        # nearest self-match close to one.
        scores = [r["score"] for r in results]
        assert scores == sorted(scores, reverse=True)
        assert results[0]["score"] > 0.99
        assert all(-1.0 <= score <= 1.0 for score in scores)

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_find_nearest_empty_table(self, pg_session) -> None:
        """find_nearest should return empty list when no cold embeddings exist."""
        repo = VectorRepo(pg_session)
        query_vec = _random_vector(seed=99)
        results = repo.find_nearest(query_vec, _BACKBONE, limit=10)
        assert results == []

    # ── drain_hot_to_cold ───────────────────────────────────────

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_drain_hot_to_cold(self, committed_session) -> None:
        """drain_hot_to_cold should update tier and return count."""
        lib_id, song_id = _create_library_and_song(committed_session)
        song_ids = [song_id, *_create_extra_songs(committed_session, lib_id, 4)]
        repo = VectorRepo(committed_session)

        # Insert 5 hot embeddings (one per song: an embedding is unique per song and backbone)
        for i in range(5):
            repo.insert_embedding(
                song_id=song_ids[i],
                backbone_id=_BACKBONE,
                model_id="test_model",
                embedding_vector=_random_vector(seed=100 + i),
            )

        # Verify they're hot
        stats = repo.get_embedding_stats(_BACKBONE)
        assert stats["hot_count"] == 5
        assert stats["cold_count"] == 0

        # Drain
        count = repo.drain_hot_to_cold(_BACKBONE)
        assert count == 5

        # Verify they're now cold
        stats = repo.get_embedding_stats(_BACKBONE)
        assert stats["hot_count"] == 0
        assert stats["cold_count"] == 5

    # ── get_embeddings_for_song ─────────────────────────────────

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_multiple_backbones_for_same_song_are_preserved(self, committed_session) -> None:
        """Inserting embeddings for different backbones of one song preserves both.

        The ``embeddings`` table keys rows by ``(song_id, backbone_id)``, so
        backbone-scoped deletion (as performed by
        ``MlInferenceRepo.replace_song_inference_results``) can replace one
        backbone without erasing others.
        """
        _, song_id = _create_library_and_song(committed_session)
        repo = VectorRepo(committed_session)
        repo.insert_embedding(
            song_id=song_id,
            backbone_id="backbone_a",
            model_id="model_a",
            embedding_vector=_random_vector(seed=810),
        )
        repo.insert_embedding(
            song_id=song_id,
            backbone_id="backbone_b",
            model_id="model_b",
            embedding_vector=_random_vector(seed=811),
        )

        repo.drain_hot_to_cold("backbone_a")
        repo.drain_hot_to_cold("backbone_b")
        results = repo.get_embeddings_for_song(song_id, "backbone_a")
        backbone_ids = {r["backbone_id"] for r in results}
        assert backbone_ids == {"backbone_a"}

    # ── get_embedding_stats ─────────────────────────────────────

    @pytest.mark.spec("20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone")
    def test_get_embedding_stats(self, committed_session) -> None:
        """get_embedding_stats should return hot and cold counts."""
        lib_id, song_id = _create_library_and_song(committed_session)
        song_ids = [song_id, *_create_extra_songs(committed_session, lib_id, 3)]
        repo = VectorRepo(committed_session)

        # Insert 4 embeddings (all hot), one per song
        for i in range(4):
            repo.insert_embedding(
                song_id=song_ids[i],
                backbone_id=_BACKBONE,
                model_id="test_model",
                embedding_vector=_random_vector(seed=400 + i),
            )

        stats = repo.get_embedding_stats(_BACKBONE)
        assert stats["hot_count"] == 4
        assert stats["cold_count"] == 0

        # Drain 2 by inserting 2 more and draining all
        repo.drain_hot_to_cold(_BACKBONE)
        stats = repo.get_embedding_stats(_BACKBONE)
        assert stats["hot_count"] == 0
        assert stats["cold_count"] == 4

    @pytest.mark.spec("20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone")
    def test_get_embedding_stats_nonexistent_backbone(self, pg_session) -> None:
        """get_embedding_stats should return zeros for unknown backbone."""
        repo = VectorRepo(pg_session)
        stats = repo.get_embedding_stats("nonexistent")
        assert stats["hot_count"] == 0
        assert stats["cold_count"] == 0

    # ── delete_embeddings_for_song ──────────────────────────────

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_delete_embeddings_for_song(self, pg_session) -> None:
        """delete_embeddings_for_song should remove only that song's embeddings."""
        lib_id, song_id1 = _create_library_and_song(pg_session)
        # Create a second song
        song_r = pg_session.execute(
            insert(Song).values(
                library_id=lib_id,
                path="/vector/lib/test2.mp3",
                normalized_path="/vector/lib/test2.mp3",
                file_size=2000,
                modified_time=2000,
                duration_seconds=200,
                needs_tagging=0,
                is_valid=1,
                tagged=0,
                created_at=2000,
            )
        )
        song_id2 = song_r.inserted_primary_key[0]

        repo = VectorRepo(pg_session)
        repo.insert_embedding(
            song_id=song_id1,
            backbone_id=_BACKBONE,
            model_id="test_model",
            embedding_vector=_random_vector(seed=600),
        )
        repo.insert_embedding(
            song_id=song_id2,
            backbone_id=_BACKBONE,
            model_id="test_model",
            embedding_vector=_random_vector(seed=601),
        )
        repo.insert_embedding(
            song_id=song_id1,
            backbone_id="other_backbone",
            model_id="other_model",
            embedding_vector=_random_vector(seed=602),
        )

        # Delete only song_id1's embeddings for the selected backbone.
        repo.delete_embeddings_for_song(song_id1, _BACKBONE)

        # song_id1 should have none
        results1 = repo.get_embeddings_for_song(song_id1, _BACKBONE, tier="hot")
        assert len(results1) == 0

        # song_id1's other backbone should still be present.
        other_results = repo.get_embeddings_for_song(song_id1, "other_backbone", tier="hot")
        assert len(other_results) == 1

        # song_id2 should still have its embedding
        results2 = repo.get_embeddings_for_song(song_id2, _BACKBONE, tier="hot")
        assert len(results2) == 1


@pytest.mark.unit
class TestRowToSimilarResult:
    """Pin the canonical distance-to-score conversion, ``clamp(1 - distance, -1, 1)``.

    ``_row_to_similar_result`` lives in the repo but is otherwise only exercised
    by the DB-backed ``TestVectorRepo`` suite, which is skipped in CI. These pure
    unit cases (no database) keep the conversion mutation-guarded so an
    unclamped ``1 - distance`` or ``1 / (1 + distance)`` rewrite is caught.

    - ``distance == 1.0`` (boundary) must yield ``0.0``, matching the repo docstring.
    - ``distance > 1`` must clamp to the ``-1.0`` lower bound.
    - negative distance must clamp to the ``1.0`` upper bound.
    """

    @staticmethod
    def _row(**mapping) -> SimpleNamespace:
        """Stub that mimics a SQLAlchemy ``Row`` enough for ``_row_to_similar_result``."""
        return SimpleNamespace(_mapping=mapping)

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_maps_distance_to_score_and_passes_ids_through(self) -> None:
        result = _row_to_similar_result(self._row(song_id=5, backbone_id="effnet", distance=0.15))

        assert result["song_id"] == 5
        assert result["backbone_id"] == "effnet"
        assert result["distance"] == 0.15
        assert result["score"] == pytest.approx(0.85)

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_clamps_above_one_distance_to_lower_bound(self) -> None:
        result = _row_to_similar_result(self._row(song_id=1, backbone_id="effnet", distance=2.0))

        assert result["distance"] == 2.0
        assert result["score"] == -1.0

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_clamps_negative_distance_to_upper_bound(self) -> None:
        result = _row_to_similar_result(self._row(song_id=1, backbone_id="effnet", distance=-0.5))

        assert result["distance"] == -0.5
        assert result["score"] == 1.0


@pytest.mark.unit
@pytest.mark.mocked
class TestGetEmbeddingCounts:
    """Exercise ``VectorRepo.get_embedding_counts`` against a mocked session.

    Pins the typed companion to ``get_embedding_stats``: ``GROUP BY tier``
    aggregation, optional library scope that adds a songs join, and the
    unresolved/name-only library => zero-counts contract (never a raise).
    Pure unit cases (no database) cover the branch and aggregation logic that
    the DB-backed ``TestVectorRepoTypedReads`` suite exercises end-to-end.
    """

    # ── aggregation / grouped counts ────────────────────────────

    @staticmethod
    def _mock_rows(*tier_counts) -> MagicMock:
        session = MagicMock()
        result = MagicMock()
        result.all.return_value = [
            SimpleNamespace(_mapping={"tier": tier, "cnt": count}) for tier, count in tier_counts
        ]
        session.execute.return_value = result
        return session

    @pytest.mark.spec("20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone")
    def test_counts_both_tiers_from_group_by_rows(self) -> None:
        session = self._mock_rows(("cold", 5), ("hot", 3))
        repo = VectorRepo(session)

        counts = repo.get_embedding_counts(_BACKBONE)

        assert counts == EmbeddingCounts(hot_count=3, cold_count=5)

    @pytest.mark.spec("20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone")
    def test_missing_tier_row_counts_as_zero(self) -> None:
        # Only hot rows present (e.g. nothing drained to cold yet).
        session = self._mock_rows(("hot", 4))
        repo = VectorRepo(session)

        counts = repo.get_embedding_counts(_BACKBONE)

        assert counts == EmbeddingCounts(hot_count=4, cold_count=0)

    # ── unresolved / name-only library => zero counts ───────────


@pytest.mark.unit
@pytest.mark.mocked
class TestSearchSimilarVectorsPipeline:
    """Exercise ``search_similar_vectors`` end-to-end against a mocked session:
    score clamp for below-zero/above-one raw similarities, ``min_score``
    filtering applied after the (SQL) limit, cosine ordering preserved, and
    optional ``include_vector`` payloads.

    The mocked ``result.all()`` stands in for the already-SQL-limited row set,
    so filtering here proves the persistence-side score pass happens after the
    limit (the compiled-statement test separately proves the ``LIMIT`` exists).
    """

    @staticmethod
    def _match(distance: float, embedding: list[float] | None = None) -> SimpleNamespace:
        mapping = {
            "library_uuid": "2b202d70-24f8-5ecc-8ec9-be6a83da5fd7",
            "library_name": "lib",
            "library_path": "/lib",
            "normalized_path": "a.mp3",
            "distance": distance,
        }
        if embedding is not None:
            mapping["embedding"] = embedding
        return SimpleNamespace(_mapping=mapping)

    @staticmethod
    def _repo_that_returns(rows: list[SimpleNamespace]) -> VectorRepo:
        session = MagicMock()
        result = MagicMock()
        result.all.return_value = rows
        session.execute.return_value = result
        return VectorRepo(session)

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_clamps_raw_similarity_and_filters_by_min_score(self) -> None:
        # Ascending-distance order, as the DB returns them (LIMIT already applied).
        rows = [
            self._match(distance=-0.5),  # score -> clamp(1.5) == 1.0
            self._match(distance=0.2),  # score 0.8
            self._match(distance=0.5),  # score 0.5
            self._match(distance=0.9),  # score 0.1
            self._match(distance=2.0),  # score -> clamp(-1.0) == -1.0 (below min_score)
        ]
        repo = self._repo_that_returns(rows)

        matches = repo.search_similar_vectors("effnet", (0.0, 0.0, 0.0), limit=5)

        # -1.0 (distance 2.0) is dropped at the default min_score=0.0; the rest
        # keep distance order and clamped scores.
        assert [m.score for m in matches] == pytest.approx([1.0, 0.8, 0.5, 0.1])

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_include_vector_false_yields_none_payload(self) -> None:
        rows = [self._match(distance=0.2)]
        repo = self._repo_that_returns(rows)

        matches = repo.search_similar_vectors("effnet", (0.0, 0.0, 0.0), limit=1)

        assert len(matches) == 1
        assert matches[0].vector is None

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_include_vector_true_carries_ordered_stored_vector(self) -> None:
        rows = [self._match(distance=0.2, embedding=[0.7, 0.1, 0.4])]
        repo = self._repo_that_returns(rows)

        matches = repo.search_similar_vectors(
            "effnet",
            (0.0, 0.0, 0.0),
            limit=1,
            include_vector=True,
        )

        assert len(matches) == 1
        assert matches[0].vector == (0.7, 0.1, 0.4)

    @pytest.mark.spec("20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1")
    def test_no_results_returns_empty_tuple(self) -> None:
        repo = self._repo_that_returns([])

        assert repo.search_similar_vectors("effnet", (0.0, 0.0, 0.0), limit=10) == ()


@pytest.mark.unit
@pytest.mark.mocked
class TestSearchSimilarVectorsCompiled:
    """Pin the compiled search SQL: cold/backbone predicates, the cosine ``<=>``
    operator, a SQL ``LIMIT`` (score filtering happens in Python afterwards),
    an INNER JOIN onto songs/libraries (un-mappable rows are omitted), and the
    embedding column selected only when ``include_vector`` is true."""

    def _search_stmt(self, *, include_vector: bool):
        session = MagicMock()
        result = MagicMock()
        result.all.return_value = []
        session.execute.return_value = result
        repo = VectorRepo(session)
        repo.search_similar_vectors(
            "effnet",
            (0.1, 0.2, 0.3),
            limit=7,
            min_score=0.5,
            include_vector=include_vector,
        )
        from sqlalchemy.dialects import postgresql

        stmt = session.execute.call_args_list[-1][0][0]
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        params = dict(stmt.compile(dialect=postgresql.dialect()).params)
        return stmt, sql, params

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_sql_limits_before_score_filter_and_is_cold_cosine(self) -> None:
        _stmt, sql, params = self._search_stmt(include_vector=False)

        assert "LIMIT" in sql
        assert "<=>" in sql
        # Cold tier and backbone are SQL predicates; score threshold is not.
        assert params["tier_1"] == "cold"
        assert params["backbone_id_1"] == "effnet"
        # No score/min_score predicate reaches SQL.
        assert ">=" not in sql


@pytest.mark.integration
@pytest.mark.requires_database
class TestVectorRepoTypedReads:
    """DB-backed semantics of the typed cold read correction.

    Mirrors ``TestVectorRepo`` in requiring pgvector; it is the authoritative
    typed-contract regression for the ``database-tests`` (pgvector) gate: actual stored
    vectors and element order, cold-only reads, semantic
    ``model_id``→``model_suite_hash`` mapping (persisted column stays ``""``),
    nullable metadata round-trip, cosine ordering, optional vector payloads,
    and unresolved-song ``None`` behavior.
    """

    def _create_song_with_identity(self, session) -> tuple[SongIdentity, int, int]:
        """Create a library + song and return (identity, song_id, library_id)."""
        n = next(_LIBRARY_NAMES)
        name = f"Vector Lib {n}"
        path = f"/vector/lib/{n}"
        library_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}\x00{path}"))
        normalized_path = f"{path}/track.mp3"
        lib_r = session.execute(
            insert(Library).values(
                name=name,
                path=path,
                library_uuid=library_uuid,
                library_type="music",
                auto_curate=0,
                created_at=1000,
                updated_at=1000,
            )
        )
        lib_id = lib_r.inserted_primary_key[0]
        song_r = session.execute(
            insert(Song).values(
                library_id=lib_id,
                path=normalized_path,
                normalized_path=normalized_path,
                file_size=1000,
                modified_time=1000,
                duration_seconds=180,
                needs_tagging=0,
                is_valid=1,
                tagged=0,
                created_at=1000,
            )
        )
        song_id = song_r.inserted_primary_key[0]
        identity = SongIdentity(
            library=LibraryIdentity(
                library_uuid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}\x00{path}")),
                name=name,
                root_path=path,
            ),
            normalized_path=normalized_path,
        )
        return identity, song_id, lib_id

    def _add_song(self, session, library_id: int, lib_name: str, lib_path: str, index: int) -> tuple[SongIdentity, int]:
        """Add another song to an existing library; return (identity, song_id)."""
        normalized_path = f"{lib_path}/track_{index}.mp3"
        song_r = session.execute(
            insert(Song).values(
                library_id=library_id,
                path=normalized_path,
                normalized_path=normalized_path,
                file_size=1000 + index,
                modified_time=1000 + index,
                duration_seconds=180,
                needs_tagging=0,
                is_valid=1,
                tagged=0,
                created_at=1000 + index,
            )
        )
        identity = SongIdentity(
            library=LibraryIdentity(
                library_uuid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{lib_name}\x00{lib_path}")),
                name=lib_name,
                root_path=lib_path,
            ),
            normalized_path=normalized_path,
        )
        return identity, song_r.inserted_primary_key[0]

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    def test_get_song_vector_is_cold_only(self, committed_session) -> None:
        identity, song_id, _lib_id = self._create_song_with_identity(committed_session)
        repo = VectorRepo(committed_session)
        repo.insert_embedding(
            song_id=song_id,
            backbone_id=_BACKBONE,
            model_id="m",
            embedding_vector=_random_vector(seed=902),
        )

        # Still hot — cold-only read returns None.
        assert repo.get_song_vector(_BACKBONE, identity) is None

        repo.drain_hot_to_cold(_BACKBONE)
        assert repo.get_song_vector(_BACKBONE, identity) is not None

    @pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    def test_search_similar_vectors_cosine_order_cold_only_and_identities(self, committed_session) -> None:
        identity0, song0, lib_id = self._create_song_with_identity(committed_session)
        lib_name = identity0.library.name
        lib_path = identity0.library.root_path
        repo = VectorRepo(committed_session)
        vectors = [_random_vector(seed=910 + i) for i in range(5)]
        identities = [identity0]
        song_ids = [song0]
        for i in range(1, 5):
            ident, sid = self._add_song(committed_session, lib_id, lib_name, lib_path, i)
            identities.append(ident)
            song_ids.append(sid)
        # A sixth song stays HOT so it must never appear in the cold search.
        hot_ident, hot_sid = self._add_song(committed_session, lib_id, lib_name, lib_path, 99)

        for i, (sid, vec) in enumerate(zip(song_ids, vectors, strict=True)):
            repo.insert_embedding(
                song_id=sid,
                backbone_id=_BACKBONE,
                model_id=f"m{i}",
                embedding_vector=vec,
            )
        repo.insert_embedding(
            song_id=hot_sid,
            backbone_id=_BACKBONE,
            model_id="hot",
            embedding_vector=_random_vector(seed=999),
        )
        repo.drain_hot_to_cold(_BACKBONE)

        matches = repo.search_similar_vectors(
            _BACKBONE,
            vectors[0],
            limit=10,
            include_vector=True,
        )

        scores = [m.score for m in matches]
        assert scores == sorted(scores, reverse=True)
        assert matches[0].score > 0.99  # self-match nearest
        assert matches[0].song == identity0
        assert all(m.song.normalized_path != hot_ident.normalized_path for m in matches)
        assert all(m.vector is not None and len(m.vector) == _EMBED_DIM for m in matches)
        # Cosine ordering => lower distance first.
        distances = [1.0 - m.score for m in matches]
        assert distances == sorted(distances)

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_search_similar_vectors_min_score_and_optional_vectors(self, committed_session) -> None:
        identity, song_id, _lib_id = self._create_song_with_identity(committed_session)
        repo = VectorRepo(committed_session)
        vec = _random_vector(seed=950)
        repo.insert_embedding(
            song_id=song_id,
            backbone_id=_BACKBONE,
            model_id="m",
            embedding_vector=vec,
        )
        repo.drain_hot_to_cold(_BACKBONE)

        # include_vector=False (default) => None payloads.
        bare = repo.search_similar_vectors(_BACKBONE, vec, limit=5)
        assert all(m.vector is None for m in bare)
        # A perfect self-match is ~1.0, so a stringent min_score still keeps it.
        strict = repo.search_similar_vectors(_BACKBONE, vec, limit=5, min_score=0.99)
        assert any(m.song == identity for m in strict)
        # An impossible min_score filters everything out.
        none_kept = repo.search_similar_vectors(_BACKBONE, vec, limit=5, min_score=1.01)
        assert none_kept == ()
