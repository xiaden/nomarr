"""VectorRepo — embedding storage and ANN search for the ``embeddings`` table.

Uses SQLAlchemy Core against the single ``embeddings`` table with pgvector
``<=>`` operator for approximate nearest-neighbour search on cold-tier
embeddings.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, cast

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import Float, Table, delete, func, insert, select, text, update
from sqlalchemy import cast as sa_cast

from nomarr.helpers.constants.db_batches import VECTOR_DRAIN_BATCH
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import (
    ColdVectors,
    ColdVectorSignature,
    EmbeddingCounts,
    SongVector,
    VectorMatch,
)
from nomarr.helpers.dto.vector_repo_dto import EmbeddingRecord, SimilarResult
from nomarr.helpers.time_helper import now_ms
from nomarr.helpers.vector_params_helper import get_ef_search
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.engine import Engine, Row
    from sqlalchemy.orm import Session, scoped_session

_T = cast("Table", Embedding.__table__)

_HNSW_PREFIX = "ix_embeddings_cold_hnsw_"

# Rows per drain statement: ~4 s of HNSW inserts for effnet, well under the 30 s statement timeout.


def _hnsw_index_name(backbone_id: str) -> str:
    """Per-backbone cold HNSW index name (identifier-safe)."""
    return _HNSW_PREFIX + re.sub(r"[^a-z0-9_]", "_", backbone_id.lower())


def _distance(query: Sequence[float]) -> Any:
    """Cosine distance against the column cast to the query's dimension.

    The cast matches the per-backbone HNSW expression index, so ANN search
    uses it; rows of another dimension are excluded by the backbone filter.
    """
    vector = [float(v) for v in query]  # pgvector binds lists/ndarrays, not tuples
    distance = sa_cast(_T.c.embedding, HALFVEC(len(vector))).op("<=>", return_type=Float)
    return distance(sa_cast(vector, HALFVEC(len(vector))))


def _row_to_embedding_record(row: Row[*tuple[Any, ...]]) -> EmbeddingRecord:
    """Convert a SQLAlchemy ``Row`` to an ``EmbeddingRecord`` TypedDict."""
    m = row._mapping
    return EmbeddingRecord(
        id=m["id"],
        song_id=m["song_id"],
        backbone_id=m["backbone_id"],
        tier=m["tier"],
        embed_dim=m["embed_dim"],
        model_suite_hash=m["model_suite_hash"],
        num_segments=m["num_segments"],
        segmentation_hash=m["segmentation_hash"],
        genres=m["genres"],
        created_at=m["created_at"],
        updated_at=m["updated_at"],
    )


def _row_to_similar_result(row: Row[*tuple[Any, ...]]) -> SimilarResult:
    """Convert pgvector cosine distance to the public similarity score."""
    m = row._mapping
    # pgvector returns cosine distance; expose the API's [-1, 1] similarity.
    distance = float(m["distance"])
    score = _cosine_distance_to_score(distance)
    return SimilarResult(
        song_id=m["song_id"],
        backbone_id=m["backbone_id"],
        distance=distance,
        score=score,
    )


def _cosine_distance_to_score(distance: float) -> float:
    """Convert a pgvector cosine distance to the ``[-1, 1]`` similarity score.

    The single canonical formula is ``clamp(1 - distance, -1, 1)``, shared by
    the legacy :data:`SimilarResult` mapper and the typed :class:`VectorMatch`
    read path.  No score is ever stored; it is always derived on read.
    """
    return max(-1.0, min(1.0, 1.0 - distance))


def _row_to_song_vector(row: Row[*tuple[Any, ...]], song: SongIdentity, backbone: str) -> SongVector:
    """Convert a cold embedding ``Row`` to a domain :class:`SongVector`.

    ``vector`` is the actual stored embedding as an ordered tuple of floats.
    The semantic ``model_suite_hash`` is read from the persisted ``model_id``
    (the persisted ``model_suite_hash`` column stays ``""`` inside persistence);
    a null ``model_id`` maps to ``None``.  ``genres`` preserves the ``None``
    versus non-empty distinction.
    """
    m = row._mapping
    return SongVector(
        song=song,
        backbone=backbone,
        vector=tuple(float(v) for v in m["embedding"]),
        model_suite_hash=m["model_id"],
        num_segments=m["num_segments"],
        segmentation_hash=m["segmentation_hash"],
        genres=tuple(m["genres"]) if m["genres"] is not None else None,
    )


def _row_to_vector_match(
    row: Row[*tuple[Any, ...]],
    backbone: str,
    score: float,
    *,
    include_vector: bool,
) -> VectorMatch:
    """Convert a joined ANN-search row to a domain :class:`VectorMatch`.

    The row carries the song-identity columns (library UUID, library name,
    library path, song normalized path) resolved through the persistence-owned
    song/library join.  The embedding column is present only when *include_vector*
    is true; otherwise the payload ``vector`` is ``None``.
    """
    m = row._mapping
    return VectorMatch(
        song=SongIdentity(
            library=LibraryIdentity(
                library_uuid=m["library_uuid"],
                name=m["library_name"],
                root_path=m["library_path"],
            ),
            normalized_path=m["normalized_path"],
        ),
        backbone=backbone,
        score=score,
        vector=tuple(float(v) for v in m["embedding"]) if include_vector else None,
    )


class VectorRepo:
    """Repository for the ``embeddings`` table.

    Provides embedding insert, ANN similarity search, hot/cold tier
    lifecycle management, and maintenance operations (delete/truncate).
    """

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    # ── insert ──────────────────────────────────────────────────

    def insert_embedding(
        self,
        song_id: int,
        backbone_id: str,
        model_id: str,
        embedding_vector: list[float],
        genres: list[str] | None = None,
    ) -> EmbeddingRecord:
        """Insert an embedding row with ``tier='hot'``.

        ``embed_dim`` is computed automatically from *embedding_vector*.
        ``model_suite_hash`` is set to ``""`` (NOT NULL placeholder) —
        populated later by the model-suite tracking pipeline.
        ``num_segments`` and ``segmentation_hash`` are ``None`` — populated
        later by the segmentation analysis pipeline.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                now = now_ms().value
                stmt = (
                    insert(_T)
                    .values(
                        song_id=song_id,
                        backbone_id=backbone_id,
                        model_id=model_id,
                        embed_dim=len(embedding_vector),
                        model_suite_hash="",
                        num_segments=None,
                        segmentation_hash=None,
                        embedding=embedding_vector,
                        genres=genres,
                        tier="hot",
                        created_at=now,
                        updated_at=now,
                    )
                    .returning(_T)
                )
                result = self._session.execute(stmt)
                row = result.fetchone()
            self._session.commit()
            assert row is not None  # RETURNING always yields a row on success
            return _row_to_embedding_record(row)

    # ── ANN search ──────────────────────────────────────────────

    def find_nearest(
        self,
        embedding: list[float],
        backbone_id: str,
        limit: int = 10,
        ef_search: int | None = None,
    ) -> list[SimilarResult]:
        """Approximate nearest-neighbour search using pgvector ``<=>``.

        The SQL query orders by cosine distance (ascending), then the mapper
        exposes the equivalent ``score = clamp(1 - distance, -1, 1)``. Thus
        returned ``score`` values are cosine similarities in the documented
        ``[-1, 1]`` range and are ordered highest first. Only cold-tier
        embeddings are searched.

        Args:
            embedding: Query embedding vector.
            backbone_id: Backbone identifier to filter cold-tier rows.
            limit: Maximum number of results to return (default: 10).
            ef_search: HNSW query-time search width.  When ``None``, computed
                via :func:`~nomarr.helpers.vector_params_helper.get_ef_search`
                with a medium-collection default.

        """
        with map_persistence_exceptions(self._session):
            if ef_search is None:
                ef_search = get_ef_search(0)  # sensible default for unknown size
            self._session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            self._session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))

            distance_expr = _distance(embedding)
            stmt = (
                select(
                    _T.c.song_id,
                    _T.c.backbone_id,
                    distance_expr.label("distance"),
                )
                .where(
                    _T.c.tier == "cold",
                    _T.c.backbone_id == backbone_id,
                )
                .order_by(distance_expr)
                .limit(limit)
            )
            result = self._session.execute(stmt)
            return [_row_to_similar_result(r) for r in result.all()]

    # ── tier lifecycle ──────────────────────────────────────────

    def drain_hot_to_cold(self, backbone_id: str, chunk: int = VECTOR_DRAIN_BATCH) -> int:
        """Move all hot-tier embeddings to cold for a given backbone.

        Every row that turns cold is inserted into the backbone's partial HNSW
        index by the same UPDATE, which costs ~4 ms per 1280-dim effnet row
        (RTX-host Postgres, 2026-11-28). One UPDATE over a large backlog ran into
        the 30 s statement timeout and moved nothing (25,809 effnet rows), so the
        rows move in chunks of *chunk*, each its own statement and commit. Rows
        added while the drain runs are moved too. Returns the number moved.
        """
        moved = 0
        while True:
            with map_persistence_exceptions(self._session):
                with self._session.begin_nested():
                    batch = (
                        select(_T.c.id)
                        .where(_T.c.backbone_id == backbone_id, _T.c.tier == "hot")
                        .order_by(_T.c.id)
                        .limit(chunk)
                        .scalar_subquery()
                    )
                    stmt = update(_T).where(_T.c.id.in_(batch)).values(tier="cold", updated_at=now_ms().value)
                    result = self._session.execute(stmt)
                self._session.commit()
            count = int(result.rowcount)  # type: ignore[attr-defined]  # CursorResult.rowcount is int at runtime
            moved += count
            if count < chunk:
                break
        if moved:
            self.ensure_cold_hnsw_index(backbone_id)
        return moved

    def ensure_cold_hnsw_index(self, backbone_id: str) -> None:
        """Create the backbone's partial cold-tier HNSW index if it does not exist.

        The index is on ``embedding::halfvec(dim)`` where ``dim`` is the
        backbone's embedding size, with the same cosine ops and build
        parameters for every backbone.
        """
        # The size is read in its own short transaction, which ends before the build:
        # the build can take minutes, and the session must not sit in a transaction.
        with map_persistence_exceptions(self._session):
            dim = self._session.execute(select(_T.c.embed_dim).where(_T.c.backbone_id == backbone_id).limit(1)).scalar()
        if dim is None:
            return
        with map_persistence_exceptions(self._session):
            name = _hnsw_index_name(backbone_id)
            engine = cast("Engine", self._session.get_bind())
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                # Enough build memory that HNSW construction stays in RAM. A first build
                # over a whole library can outlast the engine's 30 s statement timeout, and
                # CONCURRENTLY does not block other work while it runs.
                connection.execute(text("SET maintenance_work_mem = '2GB'"))
                connection.execute(text("SET statement_timeout = 0"))
                connection.execute(
                    text(
                        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON embeddings "
                        f"USING hnsw ((embedding::halfvec({int(dim)})) halfvec_cosine_ops) "
                        "WITH (m = 16, ef_construction = 200) "
                        "WHERE tier = 'cold' AND backbone_id = :backbone"
                    ).bindparams(backbone=backbone_id)
                )

    # ── queries ─────────────────────────────────────────────────

    def get_embeddings_for_song(
        self,
        song_id: int,
        backbone_id: str,
        tier: str = "cold",
    ) -> list[EmbeddingRecord]:
        """Return embeddings for a song, backbone, and tier."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(
                _T.c.song_id == song_id,
                _T.c.backbone_id == backbone_id,
                _T.c.tier == tier,
            )
            result = self._session.execute(stmt)
            return [_row_to_embedding_record(r) for r in result.all()]

    # ── typed domain reads ──────────────────────────────────────
    #
    # These read paths are the corrected caller-facing vector contract: they
    # take UUID ``SongIdentity`` values, return domain ``SongVector`` /
    # ``VectorMatch`` objects, and never expose a storage id, row, table name,
    # timestamp, or storage DTO to callers.  Mapping and identity resolution
    # stay entirely inside this repository.

    def _resolve_song_storage_id(self, song: SongIdentity) -> int | None:
        """Resolve a UUID ``SongIdentity`` to its storage ``songs.id``.

        Mirrors the established library_tags/app_repo resolution pattern: the
        owning library is resolved by ``libraries.library_uuid`` (ADR-048), then
        the song's normalized path within it.  A missing library or missing
        normalized path resolves to ``None``.  The id is used only to reach the
        row inside this repository and never crosses the boundary.
        """
        stmt = (
            select(Song.__table__.c.id)
            .select_from(Song.__table__.join(Library.__table__, Song.__table__.c.library_id == Library.__table__.c.id))
            .where(
                Library.__table__.c.library_uuid == song.library.library_uuid,
                Song.__table__.c.normalized_path == song.normalized_path,
            )
        )
        row = self._session.execute(stmt).fetchone()
        return row[0] if row is not None else None

    def _resolve_library_storage_id(self, library: LibraryIdentity) -> int | None:
        """Resolve a UUID :class:`LibraryIdentity` to its storage ``libraries.id``.

        A missing ``library_uuid`` resolves to ``None``.  The id is used only to
        reach the row inside this repository and never crosses the boundary.
        """
        stmt = select(Library.__table__.c.id).where(
            Library.__table__.c.library_uuid == library.library_uuid,
        )
        row = self._session.execute(stmt).fetchone()
        return row[0] if row is not None else None

    def get_song_vector(self, backbone: str, song: SongIdentity) -> SongVector | None:
        """Return the single cold-tier stored vector for a ``(backbone, song)``.

        Cold-only: only ``tier = 'cold'`` rows are read.  *song* is a natural
        :class:`SongIdentity` (never a storage id); an unresolved song (missing
        library/path, or a ``root_path``-less name-only identity) returns
        ``None``.  The returned :class:`SongVector` carries the actual stored
        embedding as an ordered tuple plus the semantic ``model_suite_hash``
        (read from the persisted ``model_id``) and nullable segmentation/genre
        metadata.  No row, table name, timestamp, or storage id escapes the
        repository.
        """
        with map_persistence_exceptions(self._session):
            song_id = self._resolve_song_storage_id(song)
            if song_id is None:
                return None
            stmt = select(
                _T.c.embedding,
                _T.c.model_id,
                _T.c.num_segments,
                _T.c.segmentation_hash,
                _T.c.genres,
            ).where(
                _T.c.song_id == song_id,
                _T.c.backbone_id == backbone,
                _T.c.tier == "cold",
            )
            row = self._session.execute(stmt).fetchone()
            if row is None:
                return None
            return _row_to_song_vector(row, song, backbone)

    def search_similar_vectors(
        self,
        backbone: str,
        query_vector: Sequence[float],
        *,
        limit: int,
        min_score: float = 0.0,
        include_vector: bool = False,
    ) -> tuple[VectorMatch, ...]:
        """Approximate nearest-neighbour search returning domain ``VectorMatch``.

        Cold/backbone ANN query on the ``embeddings`` table using pgvector
        ``<=>`` with the same ``SET LOCAL`` HNSW settings as :meth:`find_nearest`.
        Rows are ordered by cosine distance ascending and the SQL ``LIMIT`` is
        applied *before* the persistence-side score filter:
        ``score = clamp(1 - distance, -1, 1)`` is computed per row and matches
        below *min_score* are dropped only after the SQL limit.  ``include_vector``
        controls whether each match carries its stored vector as an ordered
        tuple (``False`` selects no embedding column).  Song identities are
        resolved through the persistence-owned song/library join; any row whose
        song cannot be mapped back to a :class:`SongIdentity` is omitted.
        Single pass — no second search/refill.
        """
        with map_persistence_exceptions(self._session):
            ef_search = get_ef_search(0)  # sensible default for unknown size
            self._session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            self._session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))

            distance_expr = _distance(query_vector)
            columns: list[Any] = [
                Library.__table__.c.library_uuid.label("library_uuid"),
                Library.__table__.c.name.label("library_name"),
                Library.__table__.c.path.label("library_path"),
                Song.__table__.c.normalized_path,
                _T.c.backbone_id,
                distance_expr.label("distance"),
            ]
            if include_vector:
                columns.append(_T.c.embedding)
            stmt = (
                select(*columns)
                .select_from(
                    _T.join(Song.__table__, _T.c.song_id == Song.__table__.c.id).join(
                        Library.__table__, Song.__table__.c.library_id == Library.__table__.c.id
                    )
                )
                .where(
                    _T.c.tier == "cold",
                    _T.c.backbone_id == backbone,
                )
                .order_by(distance_expr)
                .limit(limit)
            )
            result = self._session.execute(stmt)
            matches: list[VectorMatch] = []
            for row in result.all():
                score = _cosine_distance_to_score(float(row._mapping["distance"]))
                if score < min_score:
                    continue
                matches.append(_row_to_vector_match(row, backbone, score, include_vector=include_vector))
            return tuple(matches)

    def cold_vector_signature(self, backbone: str) -> ColdVectorSignature:
        """Count and newest ``updated_at`` of the backbone's cold vectors (a cache key for indexes built from them)."""
        with map_persistence_exceptions(self._session):
            row = self._session.execute(
                select(func.count(), func.coalesce(func.max(_T.c.updated_at), 0)).where(
                    _T.c.tier == "cold", _T.c.backbone_id == backbone
                )
            ).one()
            return ColdVectorSignature(count=int(row[0]), last_updated_ms=int(row[1]))

    def list_cold_vectors(self, backbone: str) -> ColdVectors:
        """Every cold vector of *backbone* with its song, read in binary (half precision on disk).

        ``halfvec_send`` gives two int16 header fields then big-endian float16
        values, which load about ten times faster than the text form.
        """
        import numpy as np

        with map_persistence_exceptions(self._session):
            signature = self.cold_vector_signature(backbone)
            stmt = (
                select(
                    Library.__table__.c.library_uuid,
                    Song.__table__.c.normalized_path,
                    func.halfvec_send(_T.c.embedding),
                )
                .select_from(
                    _T.join(Song.__table__, _T.c.song_id == Song.__table__.c.id).join(
                        Library.__table__, Song.__table__.c.library_id == Library.__table__.c.id
                    )
                )
                .where(_T.c.tier == "cold", _T.c.backbone_id == backbone)
                .order_by(Library.__table__.c.library_uuid, Song.__table__.c.normalized_path)
            )
            songs: list[SongIdentity] = []
            rows: list[np.ndarray] = []
            libraries: dict[str, LibraryIdentity] = {}
            for library_uuid, normalized_path, payload in self._session.execute(stmt):
                library = libraries.setdefault(library_uuid, LibraryIdentity(library_uuid=library_uuid))
                songs.append(SongIdentity(library=library, normalized_path=normalized_path))
                rows.append(np.frombuffer(bytes(payload), dtype=">f2", offset=4))
            vectors = np.stack(rows).astype(np.float32) if rows else np.zeros((0, 0), dtype=np.float32)
            return ColdVectors(songs=tuple(songs), vectors=vectors, signature=signature)

    def get_embedding_counts(self, backbone: str, library: LibraryIdentity | None = None) -> EmbeddingCounts:
        """Return hot/cold embedding tallies for a backbone, optionally by library.

        Typed companion to the legacy dict-returning :meth:`get_embedding_stats`.
        Mirrors its ``GROUP BY tier`` SQL and join-``songs``-for-library scope, but
        takes a UUID :class:`LibraryIdentity` (never a storage id) and returns
        a domain :class:`EmbeddingCounts`.  *library* resolution mirrors
        :meth:`_resolve_library_storage_id`: an unresolved library yields zero
        counts in that library (counts of ``0``), never a raise.  Unscoped
        (``library is None``) counts span all libraries for the backbone.
        """
        with map_persistence_exceptions(self._session):
            library_id: int | None = None
            if library is not None:
                library_id = self._resolve_library_storage_id(library)
            if library is not None and library_id is None:
                return EmbeddingCounts(hot_count=0, cold_count=0)
            stmt = select(_T.c.tier, func.count().label("cnt")).where(_T.c.backbone_id == backbone)
            if library_id is not None:
                stmt = stmt.join(Song.__table__, _T.c.song_id == Song.__table__.c.id).where(
                    Song.__table__.c.library_id == library_id
                )
            stmt = stmt.group_by(_T.c.tier)
            result = self._session.execute(stmt)
            hot_count = 0
            cold_count = 0
            for row in result.all():
                m = row._mapping
                tier = m["tier"]
                cnt = m["cnt"]
                if tier == "hot":
                    hot_count = cnt
                elif tier == "cold":
                    cold_count = cnt
            return EmbeddingCounts(hot_count=hot_count, cold_count=cold_count)

    def count_cold_embeddings(self, backbone_id: str) -> int:
        """Count cold-tier embeddings for a given backbone."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(func.count())
                .select_from(_T)
                .where(
                    _T.c.tier == "cold",
                    _T.c.backbone_id == backbone_id,
                )
            )
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def get_embedding_stats(self, backbone_id: str, library_id: int | None = None) -> dict[str, int]:
        """Return hot and cold embedding counts, optionally scoped to a library."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T.c.tier, func.count().label("cnt")).where(_T.c.backbone_id == backbone_id)
            if library_id is not None:
                stmt = stmt.join(Song.__table__, _T.c.song_id == Song.__table__.c.id).where(
                    Song.__table__.c.library_id == library_id
                )
            stmt = stmt.group_by(_T.c.tier)
            result = self._session.execute(stmt)
            counts: dict[str, int] = {"hot_count": 0, "cold_count": 0}
            for row in result.all():
                m = row._mapping
                tier = m["tier"]
                cnt = m["cnt"]
                if tier == "hot":
                    counts["hot_count"] = cnt
                elif tier == "cold":
                    counts["cold_count"] = cnt
            return counts

    def has_cold_hnsw_index(self, backbone_id: str) -> bool:
        """Return whether the backbone's cold-tier HNSW index exists."""
        with map_persistence_exceptions(self._session):
            result = self._session.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE indexname = :name)"),
                {"name": _hnsw_index_name(backbone_id)},
            )
            return bool(result.scalar())

    def rebuild_cold_hnsw_index(self, backbone_id: str) -> None:
        """Rebuild (or create) the backbone's cold-tier HNSW index outside a transaction."""
        if not self.has_cold_hnsw_index(backbone_id):
            self.ensure_cold_hnsw_index(backbone_id)
            return
        with map_persistence_exceptions(self._session):
            engine = cast("Engine", self._session.get_bind())
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.execute(text(f"REINDEX INDEX CONCURRENTLY {_hnsw_index_name(backbone_id)}"))

    def count_missing_genres(self, backbone_id: str) -> int:
        """Count embeddings missing genres for a backbone."""
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_T).where(_T.c.backbone_id == backbone_id, _T.c.genres.is_(None))
            result = self._session.execute(stmt)
            return int(result.scalar() or 0)

    def backfill_genres(self, backbone_id: str) -> int:
        """Populate missing cold embedding genres from the song genre tags."""
        with map_persistence_exceptions(self._session):
            genre_values = (
                select(func.array_agg(Tag.value))
                .select_from(SongTag.__table__.join(Tag.__table__, SongTag.tag_id == Tag.id))
                .where(SongTag.song_id == _T.c.song_id, Tag.name == "genre")
                .scalar_subquery()
            )
            stmt = (
                update(_T)
                .where(
                    _T.c.backbone_id == backbone_id,
                    _T.c.tier == "cold",
                    _T.c.genres.is_(None),
                    genre_values.is_not(None),
                )
                .values(genres=genre_values, updated_at=now_ms().value)
            )
            result = self._session.execute(stmt)
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]

    # ── delete / truncate ───────────────────────────────────────

    def delete_all_embeddings(self) -> None:
        """Delete all rows from the ``embeddings`` table."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_T))
            self._session.commit()

    def delete_embeddings_for_song(self, song_id: int, backbone_id: str) -> None:
        """Delete one song's embeddings for a specific backbone."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                stmt = delete(_T).where(
                    _T.c.song_id == song_id,
                    _T.c.backbone_id == backbone_id,
                )
                self._session.execute(stmt)
            self._session.commit()

    def truncate_embeddings(self) -> None:
        """Truncate the ``embeddings`` table (full reset).

        Uses ``TRUNCATE TABLE`` for performance on full resets — distinct
        from ``delete_all_embeddings`` only in semantic intent.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(text("TRUNCATE TABLE embeddings"))
            self._session.commit()
