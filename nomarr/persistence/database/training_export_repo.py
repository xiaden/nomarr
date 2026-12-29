"""Reads for the training export: songs that have every vector, page by page, and the export's version."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any, cast

import numpy as np
from sqlalchemy import Table, Text, and_, exists, func, or_, select
from sqlalchemy import cast as sa_cast

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.training_export_dto import ExportState, ExportVectorPage, ExportVectors
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from sqlalchemy.orm import Session, scoped_session

_EMBEDDING = cast("Table", Embedding.__table__)
_LIBRARY = cast("Table", Library.__table__)
_SONG = cast("Table", Song.__table__)
_SONG_TAG = cast("Table", SongTag.__table__)
_TAG = cast("Table", Tag.__table__)


def _wanted(backbone: str, size: int) -> Any:
    """A vector of *backbone* at the size the export states."""
    return and_(_EMBEDDING.c.backbone_id == backbone, _EMBEDDING.c.embed_dim == size)


def _sum_of_hashes(*columns: Any) -> Any:
    """An order-independent fingerprint of the rows: the sum of a 64-bit hash of *columns*."""
    return func.coalesce(func.sum(func.hashtextextended(func.concat_ws("\x1f", *columns), 0)), 0)


class TrainingExportRepo:
    """Songs with their stored vectors, in library UUID, normalized path order."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    def list_page(self, backbones: Mapping[str, int], after: SongIdentity | None, limit: int) -> ExportVectorPage:
        """Up to *limit* songs after *after* that have a vector of every backbone in *backbones*.

        Hot and cold vectors count alike. Each library is read along its (library, path) index.
        """
        with map_persistence_exceptions(self._session):
            libraries = select(_LIBRARY.c.id, _LIBRARY.c.library_uuid).order_by(_LIBRARY.c.library_uuid)
            if after is not None:
                libraries = libraries.where(_LIBRARY.c.library_uuid >= after.library.library_uuid)
            found: list[tuple[int, SongIdentity]] = []
            for library_id, library_uuid in self._session.execute(libraries).all():
                stmt = (
                    select(_SONG.c.id, _SONG.c.normalized_path)
                    .where(
                        _SONG.c.library_id == library_id,
                        *(
                            exists().where(_EMBEDDING.c.song_id == _SONG.c.id, _wanted(backbone, size))
                            for backbone, size in backbones.items()
                        ),
                    )
                    .order_by(_SONG.c.normalized_path)
                    .limit(limit + 1 - len(found))  # one more than asked: is there a next page?
                )
                if after is not None and library_uuid == after.library.library_uuid:
                    stmt = stmt.where(_SONG.c.normalized_path > after.normalized_path)
                identity = LibraryIdentity(library_uuid=library_uuid)
                found += [
                    (song_id, SongIdentity(library=identity, normalized_path=path))
                    for song_id, path in self._session.execute(stmt)
                ]
                if len(found) > limit:
                    break
            page = found[:limit]
            vectors = self._vectors(backbones, [song_id for song_id, _ in page])
            return ExportVectorPage(
                # A vector removed since the song was listed leaves the song out.
                songs=tuple(
                    ExportVectors(song=song, vectors=vectors[song_id])
                    for song_id, song in page
                    if len(vectors.get(song_id, ())) == len(backbones)
                ),
                next_after=page[-1][1] if len(found) > limit else None,
            )

    def _vectors(self, backbones: Mapping[str, int], song_ids: Sequence[int]) -> dict[int, dict[str, bytes]]:
        stmt = select(_EMBEDDING.c.song_id, _EMBEDDING.c.backbone_id, func.halfvec_send(_EMBEDDING.c.embedding)).where(
            _EMBEDDING.c.song_id.in_(song_ids),
            or_(*(_wanted(backbone, size) for backbone, size in backbones.items())),
        )
        vectors: dict[int, dict[str, bytes]] = {}
        for song_id, backbone, payload in self._session.execute(stmt):
            # halfvec_send: two int16 header fields, then big-endian float16.
            values = np.frombuffer(bytes(payload), dtype=">f2", offset=4)
            vectors.setdefault(song_id, {})[backbone] = values.astype("<f2").tobytes()
        return vectors

    def state(self, backbones: Mapping[str, int], tag_names: Sequence[str]) -> ExportState:
        """The export's version and counts.

        The version covers what the export reads: each song's library and path, its vectors (a new analysis
        inserts new rows) and its tags named in *tag_names*. Reading it hashes those rows; nothing is stored.
        """
        with map_persistence_exceptions(self._session):
            wanted = or_(*(_wanted(backbone, size) for backbone, size in backbones.items()))
            complete = (
                select(_EMBEDDING.c.song_id)
                .where(wanted)
                .group_by(_EMBEDDING.c.song_id)
                .having(func.count() == len(backbones))
                .subquery()
            )
            songs = select(
                _sum_of_hashes(_LIBRARY.c.library_uuid, _SONG.c.normalized_path, sa_cast(_SONG.c.id, Text))
            ).select_from(_SONG.join(_LIBRARY, _SONG.c.library_id == _LIBRARY.c.id))
            vectors = select(_sum_of_hashes(_EMBEDDING.c.song_id, _EMBEDDING.c.id, _EMBEDDING.c.created_at)).where(
                wanted
            )
            tags = (
                select(_sum_of_hashes(_SONG_TAG.c.song_id, _SONG_TAG.c.id, _TAG.c.name, _TAG.c.value))
                .select_from(_SONG_TAG.join(_TAG, _SONG_TAG.c.tag_id == _TAG.c.id))
                .where(_TAG.c.name.in_(tag_names))
            )
            row = self._session.execute(
                select(
                    select(func.count()).select_from(_SONG).scalar_subquery(),
                    select(func.count()).select_from(complete).scalar_subquery(),
                    songs.scalar_subquery(),
                    vectors.scalar_subquery(),
                    tags.scalar_subquery(),
                )
            ).one()
            total, exported = int(row[0]), int(row[1])
            digest = hashlib.sha256("/".join(str(value) for value in row).encode()).hexdigest()[:32]
            return ExportState(version=digest, songs=exported, songs_left_out=total - exported)
