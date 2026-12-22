"""EmbeddingStreamRepository — per-patch embedding streams (``ml_embedding_streams``).

Streams are written only inside the song-inference aggregate
(``MlInferenceRepo.replace_song_inference_results``), which uses
:func:`upsert_statement`; this repository reads them back.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.ml_embedding_stream import MlEmbeddingStream
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, scoped_session
    from sqlalchemy.sql.dml import Insert

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.song_repo import SongRepository

_T = cast("Table", MlEmbeddingStream.__table__)


def upsert_statement(song_id: int, stream: EmbeddingStream) -> Insert:
    """One atomic insert-or-replace of a song's stream for ``stream.backbone`` (one row per pair)."""
    values = {
        "n_patches": stream.n_patches,
        "embed_dim": stream.embed_dim,
        "patch_seconds": stream.patch_seconds,
        "hop_seconds": stream.hop_seconds,
        "embeddings": stream.embeddings,
        "loudness_db": stream.loudness_db,
    }
    insert_stmt = pg_insert(_T).values(
        song_id=song_id, backbone_id=stream.backbone, created_at=now_ms().value, **values
    )
    # created_at is refreshed on replacement: it is the stream's write time, which indexes built from streams compare.
    return insert_stmt.on_conflict_do_update(
        constraint="uq_ml_embedding_streams_song_backbone", set_={**values, "created_at": now_ms().value}
    )


def _row_to_stream(row: Row[*tuple[Any, ...]]) -> EmbeddingStream:
    m = row._mapping
    return EmbeddingStream(
        backbone=m["backbone_id"],
        n_patches=int(m["n_patches"]),
        embed_dim=int(m["embed_dim"]),
        patch_seconds=float(m["patch_seconds"]),
        hop_seconds=float(m["hop_seconds"]),
        embeddings=bytes(m["embeddings"]),
        loudness_db=bytes(m["loudness_db"]),
    )


class EmbeddingStreamRepository:
    """Reads per-patch embedding streams by semantic song identity."""

    def __init__(
        self,
        session: scoped_session[Session],
        *,
        library_repo: LibraryRepository | None = None,
        song_repo: SongRepository | None = None,
    ) -> None:
        self._session = session
        self._library_repo = library_repo
        self._song_repo = song_repo

    def _resolve_song_id(self, song: SongIdentity) -> int | None:
        if self._library_repo is None or self._song_repo is None:
            raise RuntimeError("EmbeddingStreamRepository identity resolvers are not wired")
        library = self._library_repo.get_library_by_uuid(song.library.library_uuid)
        if library is None:
            return None
        row = self._song_repo.get_song_by_normalized_path(int(library["id"]), song.normalized_path)
        return int(row["id"]) if row is not None else None

    def stream_signature(self, backbone: str) -> tuple[int, int]:
        """Count and newest write time of *backbone*'s streams: a cache key for indexes built from them."""
        with map_persistence_exceptions(self._session):
            row = self._session.execute(
                select(func.count(), func.coalesce(func.max(_T.c.created_at), 0)).where(_T.c.backbone_id == backbone)
            ).one()
            return int(row[0]), int(row[1])

    def get_stream(self, song: SongIdentity, backbone: str) -> EmbeddingStream | None:
        """The song's stream for *backbone*, or ``None`` when absent or the song is unknown."""
        song_id = self._resolve_song_id(song)
        if song_id is None:
            return None
        with map_persistence_exceptions(self._session):
            row = self._session.execute(
                select(_T).where(_T.c.song_id == song_id, _T.c.backbone_id == backbone)
            ).fetchone()
            return _row_to_stream(row) if row is not None else None
