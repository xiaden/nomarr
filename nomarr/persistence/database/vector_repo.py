"""VectorRepo — embedding storage and ANN search for the ``embeddings`` table.

Uses SQLAlchemy Core against the single ``embeddings`` table with pgvector
``<=>`` operator for approximate nearest-neighbour search on cold-tier
embeddings.
"""

from __future__ import annotations

import re
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, cast

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import (
    Float,
    Integer,
    Table,
    Text,
    all_,
    delete,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy import cast as sa_cast
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ARRAY

from nomarr.helpers.constants.db_batches import SONG_RESOLVE_BATCH, VECTOR_DRAIN_BATCH
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.constants.seasons import MARK_CONFIRMED
from nomarr.helpers.constants.vector_index import HNSW_BUILD_MEMORY, HNSW_EF_SEARCH, HNSW_LOCK_POLL_SECONDS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import (
    ColdVectors,
    ColdVectorSignature,
    EmbeddingCounts,
    MissingVectors,
    NeighbourBatch,
    SongToEmbed,
    SongVector,
    VectorMatch,
)
from nomarr.helpers.dto.vector_repo_dto import EmbeddingRecord, SimilarResult
from nomarr.helpers.time_helper import now_ms
from nomarr.helpers.vector_params_helper import get_ef_search_for_limit
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_state import SongState
from nomarr.persistence.models.song_state_assignment import SongStateAssignment
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Sequence

    import numpy as np
    from sqlalchemy.engine import Connection, Engine, Row
    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter

_T = cast("Table", Embedding.__table__)

_HNSW_PREFIX = "ix_embeddings_cold_hnsw_"

# Rows per drain statement: ~4 s of HNSW inserts for effnet, well under the 30 s statement timeout.


def _hnsw_index_name(backbone_id: str) -> str:
    """Per-backbone cold HNSW index name (identifier-safe)."""
    return _HNSW_PREFIX + re.sub(r"[^a-z0-9_]", "_", backbone_id.lower())


def _seasonal_conditions(seasonal: SeasonalFilter | None) -> list[Any]:
    """WHERE conditions for a search narrowed by season mark (none when *seasonal* is ``None``)."""
    if seasonal is None:
        return []
    songs = Song.__table__.c
    if seasonal.mode == "only":
        return [songs.season.in_(seasonal.seasons), songs.season_status == MARK_CONFIRMED]
    return [
        or_(
            songs.season_status.is_distinct_from(MARK_CONFIRMED),
            songs.season.is_(None),
            songs.season.not_in(seasonal.seasons),
        )
    ]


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
            ef_search: HNSW query-time search width.  ``None`` uses ``HNSW_EF_SEARCH``.

        """
        with map_persistence_exceptions(self._session):
            if ef_search is None:
                ef_search = HNSW_EF_SEARCH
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

    # ── insert ──────────────────────────────────────────────────

    # ── ANN search ──────────────────────────────────────────────

    # ── tier lifecycle ──────────────────────────────────────────

    def drain_hot_to_cold(self, backbone_id: str, chunk: int = VECTOR_DRAIN_BATCH) -> int:
        """Move all hot-tier embeddings to cold for a given backbone.

        Every row that turns cold is inserted into the backbone's partial HNSW
        index by the same UPDATE, which costs ~4 ms per 1280-dim effnet row
        (RTX-host Postgres, 2026-11-28). One UPDATE over a large backlog ran into
        the 30 s statement timeout and moved nothing (25,809 effnet rows), so the
        rows move in chunks of *chunk*, each its own statement and commit. Rows
        added while the drain runs are moved too. Returns the number moved.

        Afterwards the backbone has a VALID index whenever it has cold rows, also when an earlier
        build was interrupted after its rows moved (or left an invalid index behind).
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
        if not self.has_cold_hnsw_index(backbone_id) and self._has_cold_rows(backbone_id):
            self.ensure_cold_hnsw_index(backbone_id)
        return moved

    def _has_cold_rows(self, backbone_id: str) -> bool:
        with map_persistence_exceptions(self._session):
            return bool(
                self._session.execute(
                    select(exists().where(_T.c.backbone_id == backbone_id, _T.c.tier == "cold"))
                ).scalar()
            )

    def ensure_cold_hnsw_index(self, backbone_id: str) -> None:
        """Create the backbone's partial cold-tier HNSW index if it has no valid one.

        An invalid index left by an interrupted ``CREATE INDEX CONCURRENTLY`` is dropped first
        (``IF NOT EXISTS`` would skip over it).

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
            with self._index_build_connection() as connection:
                # One build per backbone at a time: an index that is invalid while another session
                # builds it must not be taken for an interrupted one. Its state is read under the lock.
                # The lock is tried, not waited for: a statement that waits keeps a snapshot, and the
                # other session's CREATE INDEX CONCURRENTLY waits for older snapshots to end, so a
                # waiting lock statement would deadlock with it. Between tries nothing is held.
                self._acquire_build_lock(connection, name)
                try:
                    state = self._index_state(name, connection)
                    if state is True:
                        return
                    if state is False:
                        connection.execute(text(f'DROP INDEX CONCURRENTLY IF EXISTS "{name}"'))
                    connection.execute(
                        text(
                            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON embeddings "
                            f"USING hnsw ((embedding::halfvec({int(dim)})) halfvec_cosine_ops) "
                            "WITH (m = 16, ef_construction = 200) "
                            "WHERE tier = 'cold' AND backbone_id = :backbone"
                        ).bindparams(backbone=backbone_id)
                    )
                finally:
                    connection.execute(text("SELECT pg_advisory_unlock(hashtext(:name))"), {"name": name})

    @staticmethod
    def _acquire_build_lock(connection: Connection, name: str) -> None:
        """Take the session-level advisory lock of index *name*, polling with ``pg_try_advisory_lock``."""
        while not connection.execute(text("SELECT pg_try_advisory_lock(hashtext(:name))"), {"name": name}).scalar():
            time.sleep(HNSW_LOCK_POLL_SECONDS)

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

    def get_song_vector(self, backbone: str, song: SongIdentity, *, include_hot: bool = False) -> SongVector | None:
        """Return the single stored vector for a ``(backbone, song)``.

        Cold-only by default: only ``tier = 'cold'`` rows are read.  With *include_hot* a hot row
        is returned when there is no cold one (a song analysed since the last promotion); hot and
        cold rows are the same column, the tier only says whether the row is indexed, so the vector
        is the same normalised form either way.  *song* is a natural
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
            )
            if not include_hot:
                stmt = stmt.where(_T.c.tier == "cold")
            row = self._session.execute(stmt).fetchone()
            if row is None:
                return None
            return _row_to_song_vector(row, song, backbone)

    def has_song_vector(self, backbone: str, song: SongIdentity, model_tag: str) -> bool:
        """Whether *song* has a *backbone* vector (any tier) made by model version *model_tag*."""
        with map_persistence_exceptions(self._session):
            song_id = self._resolve_song_storage_id(song)
            found = False
            if song_id is not None:
                found = (
                    self._session.execute(
                        select(_T.c.id).where(
                            _T.c.song_id == song_id, _T.c.backbone_id == backbone, _T.c.model_id == model_tag
                        )
                    ).first()
                    is not None
                )
            self._session.rollback()
            return found

    def search_similar_vectors(
        self,
        backbone: str,
        query_vector: Sequence[float],
        *,
        limit: int,
        min_score: float = 0.0,
        include_vector: bool = False,
        seasonal: SeasonalFilter | None = None,
        leave_out: Collection[SongIdentity] = (),
    ) -> tuple[VectorMatch, ...]:
        """Approximate nearest-neighbour search returning domain ``VectorMatch``.

        ``seasonal`` narrows the songs searched by their season mark (see :class:`SeasonalFilter`); the
        songs of one season are a small set, so they are ranked exactly instead of through the index.
        ``leave_out`` names songs that are never returned; the condition is inside the query, so the limit
        counts only songs that pass it.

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
            self._session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            self._session.execute(text(f"SET LOCAL hnsw.ef_search = {HNSW_EF_SEARCH}"))

            distance_expr = _distance(query_vector)
            left_out = self._leave_out_ids(leave_out)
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
                    *_seasonal_conditions(seasonal),
                    *([_T.c.song_id != all_(sa_cast(left_out, ARRAY(Integer)))] if left_out else []),
                )
                .order_by(distance_expr + 0 if seasonal is not None and seasonal.mode == "only" else distance_expr)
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

    def search_neighbours_batch(
        self,
        backbone: str,
        queries: np.ndarray,
        *,
        limit: int,
        seasonal: SeasonalFilter | None = None,
        leave_out: Collection[SongIdentity] = (),
    ) -> NeighbourBatch:
        """The *limit* nearest cold songs of every row of *queries* ([queries, dims]) in one statement.

        ``seasonal`` (see :class:`SeasonalFilter`) is applied inside each lateral lookup, so the limit counts
        only songs that pass it and the backbone's partial HNSW index is still the access path. ``leave_out`` names
        songs that are never returned, by the same rule.

        One lateral HNSW lookup per query on the backbone's cosine index, with the stored vectors read in
        binary (half precision) rather than as text, so a 50-query batch costs one round trip and no
        per-float conversion. Songs are returned once each; ``hits`` keeps each query's order.
        """
        import numpy as np

        dim = int(queries.shape[1])
        conditions = _seasonal_conditions(seasonal)
        season_sql = "".join(
            f" AND ({c.compile(dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True})})"
            for c in conditions
        )
        join_sql = " JOIN songs ON songs.id = e.song_id" if conditions else ""
        with map_persistence_exceptions(self._session):
            left_out = self._leave_out_ids(leave_out)
            leave_out_sql = " AND e.song_id <> ALL(CAST(:left_out AS integer[]))" if left_out else ""
            self._session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            self._session.execute(text(f"SET LOCAL hnsw.ef_search = {get_ef_search_for_limit(limit)}"))
            rows = self._session.execute(
                text(
                    "SELECT q.i, l.library_uuid, s.normalized_path, halfvec_send(n.embedding) "
                    "FROM unnest(CAST(:queries AS text[])) WITH ORDINALITY AS q(v, i) "
                    "CROSS JOIN LATERAL ("
                    f"  SELECT e.song_id, e.embedding, e.embedding::halfvec({dim}) <=> q.v::halfvec({dim}) AS d "
                    f"  FROM embeddings e{join_sql} WHERE e.tier = 'cold' AND e.backbone_id = :backbone{season_sql}{leave_out_sql} "
                    f"  ORDER BY e.embedding::halfvec({dim}) <=> q.v::halfvec({dim}) LIMIT :limit"
                    ") AS n "
                    "JOIN songs s ON s.id = n.song_id JOIN libraries l ON l.id = s.library_id "
                    "ORDER BY q.i, n.d"
                ),
                {
                    "queries": ["[" + ",".join(f"{float(v):.7g}" for v in row) + "]" for row in queries],
                    "backbone": backbone,
                    "limit": int(limit),
                    **({"left_out": left_out} if left_out else {}),
                },
            ).all()
        libraries: dict[str, LibraryIdentity] = {}
        position: dict[SongIdentity, int] = {}
        songs: list[SongIdentity] = []
        vectors: list[Any] = []
        hits: list[list[int]] = [[] for _ in range(len(queries))]
        for query_number, library_uuid, normalized_path, payload in rows:
            library = libraries.setdefault(library_uuid, LibraryIdentity(library_uuid=library_uuid))
            song = SongIdentity(library=library, normalized_path=normalized_path)
            index = position.get(song)
            if index is None:
                index = position[song] = len(songs)
                songs.append(song)
                vectors.append(np.frombuffer(bytes(payload), dtype=">f2", offset=4))
            hits[int(query_number) - 1].append(index)
        matrix = np.stack(vectors).astype(np.float32) if vectors else np.zeros((0, dim), dtype=np.float32)
        return NeighbourBatch(songs=tuple(songs), vectors=matrix, hits=tuple(np.array(h, dtype=np.int64) for h in hits))

    def _leave_out_ids(self, songs: Collection[SongIdentity]) -> list[int]:
        """Storage ids of *songs* (those that resolve), for a ``song_id <> ALL(...)`` condition."""
        pairs = [(song.library.library_uuid, song.normalized_path) for song in songs]
        ids: list[int] = []
        for start in range(0, len(pairs), SONG_RESOLVE_BATCH):
            stmt = (
                select(Song.__table__.c.id)
                .select_from(
                    Song.__table__.join(Library.__table__, Song.__table__.c.library_id == Library.__table__.c.id)
                )
                .where(
                    tuple_(Library.__table__.c.library_uuid, Song.__table__.c.normalized_path).in_(
                        pairs[start : start + SONG_RESOLVE_BATCH]
                    )
                )
            )
            ids.extend(int(row[0]) for row in self._session.execute(stmt))
        return ids

    def talk_songs(
        self,
        backbone: str,
        model_tag: str,
        talk_vectors: Sequence[Sequence[float]],
        music_vectors: Sequence[Sequence[float]],
        margin: float,
    ) -> frozenset[SongIdentity]:
        """Cold songs of *backbone* made by *model_tag* whose best talk similarity beats their best music one by *margin*.

        Both sets of description vectors are compared to each song's vector by cosine similarity
        (``1 - (a <=> b)``) in one statement; nothing is stored. Songs whose vector was made by another model
        version are never in the set.

        The descriptions are cast to vectors as a whole array, once: cast one by one inside the subquery they are
        parsed again for every song (46,668 songs: 29 s, against 0.2 s).
        """
        if not talk_vectors or not music_vectors:
            return frozenset()
        dim = len(talk_vectors[0])

        def best(parameter: str) -> str:
            return (
                f"(SELECT max(1 - (e.embedding::halfvec({dim}) <=> t.v)) "
                f"FROM unnest(CAST(:{parameter} AS halfvec[])) AS t(v))"
            )

        def literal_vectors(vectors: Sequence[Sequence[float]]) -> list[str]:
            return ["[" + ",".join(f"{float(v):.7g}" for v in row) + "]" for row in vectors]

        with map_persistence_exceptions(self._session):
            rows = self._session.execute(
                text(
                    "SELECT l.library_uuid, s.normalized_path FROM embeddings e "
                    "JOIN songs s ON s.id = e.song_id JOIN libraries l ON l.id = s.library_id "
                    "WHERE e.tier = 'cold' AND e.backbone_id = :backbone AND e.model_id = :model "
                    f"AND {best('talk')} - {best('music')} > :margin"
                ),
                {
                    "backbone": backbone,
                    "model": model_tag,
                    "talk": literal_vectors(talk_vectors),
                    "music": literal_vectors(music_vectors),
                    "margin": float(margin),
                },
            ).all()
            self._session.rollback()
        libraries: dict[str, LibraryIdentity] = {}
        return frozenset(
            SongIdentity(library=libraries.setdefault(uuid, LibraryIdentity(library_uuid=uuid)), normalized_path=path)
            for uuid, path in rows
        )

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

    @staticmethod
    def _missing_vector_filter(backbone: str, model_tag: str) -> Any:
        """Analysed songs with no vector of *backbone* made by the model version *model_tag*."""
        has_current = (
            select(1)
            .where(_T.c.song_id == Song.__table__.c.id, _T.c.backbone_id == backbone, _T.c.model_id == model_tag)
            .exists()
        )
        analysed = (
            select(1)
            .select_from(SongStateAssignment.__table__.join(SongState.__table__))
            .where(SongStateAssignment.__table__.c.song_id == Song.__table__.c.id, SongState.name == STATE_PROCESSED)
            .exists()
        )
        return analysed & ~has_current

    def list_songs_missing_vector(self, backbone: str, model_tag: str, limit: int) -> list[SongToEmbed]:
        """Up to *limit* songs that have no current *backbone* vector, in a stable order, with their file paths."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(Library.__table__.c.library_uuid, Song.__table__.c.normalized_path, Song.__table__.c.path)
                .select_from(
                    Song.__table__.join(Library.__table__, Song.__table__.c.library_id == Library.__table__.c.id)
                )
                .where(self._missing_vector_filter(backbone, model_tag))
                .order_by(Song.__table__.c.id)
                .limit(limit)
            )
            libraries: dict[str, LibraryIdentity] = {}
            found = [
                SongToEmbed(
                    song=SongIdentity(
                        library=libraries.setdefault(uuid, LibraryIdentity(library_uuid=uuid)),
                        normalized_path=normalized,
                    ),
                    path=path,
                )
                for uuid, normalized, path in self._session.execute(stmt)
            ]
            self._session.rollback()
            return found

    def count_songs_missing_vector(
        self, backbone: str, model_tag: str, unreadable_paths: Sequence[str] = ()
    ) -> tuple[MissingVectors, ...]:
        """Songs with no current *backbone* vector, per library (see :meth:`list_songs_missing_vector`).

        Songs stored at *unreadable_paths* are counted apart. A library that lacks nothing is left out.
        """
        songs = Song.__table__
        unreadable = songs.c.path == func.any(literal(list(unreadable_paths), postgresql.ARRAY(Text)))
        with map_persistence_exceptions(self._session):
            stmt = (
                select(
                    Library.__table__.c.library_uuid,
                    func.count().filter(~unreadable),
                    func.count().filter(unreadable),
                )
                .select_from(songs.join(Library.__table__, songs.c.library_id == Library.__table__.c.id))
                .where(self._missing_vector_filter(backbone, model_tag))
                .group_by(Library.__table__.c.library_uuid)
            )
            found = tuple(MissingVectors(str(uuid), int(m), int(u)) for uuid, m, u in self._session.execute(stmt))
            self._session.rollback()
            return found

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
        """Return whether the backbone's cold-tier HNSW index exists and is valid (a catalog lookup)."""
        return self._index_state(_hnsw_index_name(backbone_id)) is True

    def _index_state(self, name: str, connection: Connection | None = None) -> bool | None:
        """``True`` valid, ``False`` invalid (interrupted, or being built), ``None`` no such index."""
        query = text(
            "SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = :name"
        )
        with map_persistence_exceptions(self._session):
            executor = connection if connection is not None else self._session
            result = executor.execute(query, {"name": name}).first()
            return None if result is None else bool(result[0])

    def rebuild_cold_hnsw_index(self, backbone_id: str) -> None:
        """Rebuild (or create) the backbone's cold-tier HNSW index outside a transaction."""
        if not self.has_cold_hnsw_index(backbone_id):
            self.ensure_cold_hnsw_index(backbone_id)
            return
        name = _hnsw_index_name(backbone_id)
        with map_persistence_exceptions(self._session), self._index_build_connection() as connection:
            # A rebuild that died part-way leaves its invalid copy behind, and PostgreSQL
            # keeps updating that copy on every embedding write until it is dropped.
            self._drop_failed_rebuilds(connection, name)
            try:
                connection.execute(text(f"REINDEX INDEX CONCURRENTLY {name}"))
            except Exception:
                self._drop_failed_rebuilds(connection, name)
                raise

    @contextmanager
    def _index_build_connection(self) -> Iterator[Connection]:
        """Yield an autocommit connection fit for a whole-library HNSW build.

        CONCURRENTLY builds cannot run inside a transaction. A build over a whole
        library outlasts the engine's 30 s statement timeout, so the timeout is off,
        and build memory is raised so construction stays in RAM. Both are reset on the way out.
        """
        engine = cast("Engine", self._session.get_bind())
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text(f"SET maintenance_work_mem = '{HNSW_BUILD_MEMORY}'"))
            connection.execute(text("SET statement_timeout = 0"))
            try:
                yield connection
            finally:
                # The connection goes back to the shared pool: it must not keep the build's settings.
                try:
                    connection.execute(text("RESET statement_timeout"))
                    connection.execute(text("RESET maintenance_work_mem"))
                except Exception:
                    connection.invalidate()

    @staticmethod
    def _drop_failed_rebuilds(connection: Connection, name: str) -> None:
        """Drop the invalid ``<name>_ccnew*`` copies left by interrupted concurrent rebuilds."""
        leftovers = connection.execute(
            text(
                "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                "WHERE NOT i.indisvalid AND c.relname LIKE :pattern"
            ),
            {"pattern": f"{name}\\_ccnew%"},
        ).scalars()
        for leftover in list(leftovers):
            connection.execute(text(f'DROP INDEX CONCURRENTLY IF EXISTS "{leftover}"'))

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

    def delete_vectors_of_other_models(self, backbone_id: str, model_tag: str) -> int:
        """Delete *backbone_id*'s vectors whose ``model_id`` is not *model_tag* (NULL counts as another version).

        Only rows of that one backbone are touched. Returns the number of rows deleted.
        """
        with map_persistence_exceptions(self._session):
            stmt = delete(_T).where(
                _T.c.backbone_id == backbone_id,
                or_(_T.c.model_id.is_(None), _T.c.model_id != model_tag),
            )
            result = self._session.execute(stmt)
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]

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
