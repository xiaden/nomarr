"""LibraryMapRepo: the library map's stored layouts (``library_map_layouts``) and points (``library_map_points``).

A layout is derived data: the cold embeddings of one backbone laid out on a plane and in space. Songs are named by
``SongIdentity`` at the boundary; storage ids stay in here. Points are listed in the order of
``VectorRepo.list_cold_vectors`` (library UUID, then path), so the two line up.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

import numpy as np
from sqlalchemy import Table, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.library_map import POINT_WRITE_BATCH
from nomarr.helpers.dataclasses.library_map_dataclass import (
    LayoutCounts,
    LayoutPoints,
    LayoutRecord,
    MapPlaces,
    PendingVectors,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.library_map import LibraryMapLayout, LibraryMapPoint
from nomarr.persistence.models.song import Song
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy import ColumnElement
    from sqlalchemy.orm import Session, scoped_session

_LAYOUT = cast("Table", LibraryMapLayout.__table__)
_LAYOUT_WITHOUT_BASIS = [column for column in _LAYOUT.c if column.name != "basis"]
_POINT = cast("Table", LibraryMapPoint.__table__)
#: A point's coordinates: the flat map's two, then the 3-D map's three.
_PLACE_NAMES = ("x", "y", "space_x", "space_y", "space_z")
_PLACE = [_POINT.c[name] for name in _PLACE_NAMES]
_EMBEDDING = cast("Table", Embedding.__table__)
_SONG = cast("Table", Song.__table__)
_LIBRARY = cast("Table", Library.__table__)


def _record(row: object) -> LayoutRecord:
    m = row._mapping  # type: ignore[attr-defined]
    return LayoutRecord(
        backbone=m["backbone_id"],
        algorithm=m["algorithm"],
        params={str(k): float(v) for k, v in (m["params"] or {}).items()},
        origin_x=float(m["origin_x"]),
        origin_y=float(m["origin_y"]),
        scale=float(m["scale"]),
        space_origin=(float(m["space_origin_x"]), float(m["space_origin_y"]), float(m["space_origin_z"])),
        space_scale=float(m["space_scale"]),
        built_count=int(m["built_count"]),
        placed_count=int(m["placed_count"]),
        vector_count=int(m["vector_count"]),
        vector_updated_ms=int(m["vector_updated_ms"]),
        built_at_ms=int(m["built_at_ms"]),
        revision=int(m["revision"]),
    )


def _places(rows: Sequence[Sequence[float]]) -> MapPlaces:
    """Rows of ``_PLACE_NAMES`` values as the two coordinate arrays."""
    values = np.asarray(rows, dtype=np.float32).reshape(len(rows), len(_PLACE_NAMES))
    return MapPlaces(plane=values[:, :2], space=values[:, 2:])


def _cold(backbone: str) -> tuple[ColumnElement[bool], ...]:
    return (_EMBEDDING.c.tier == "cold", _EMBEDDING.c.backbone_id == backbone)


class LibraryMapRepo:
    """Reads and writes the stored layout of each backbone."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    # ── reads ───────────────────────────────────────────────────

    def get_layout(self, backbone: str) -> LayoutRecord | None:
        """The stored layout of *backbone*, or ``None`` if none was built."""
        with map_persistence_exceptions(self._session):
            row = self._session.execute(select(*_LAYOUT_WITHOUT_BASIS).where(_LAYOUT.c.backbone_id == backbone)).first()
            return _record(row) if row is not None else None

    def get_basis(self, backbone: str) -> bytes | None:
        """What *backbone*'s layout algorithm needs to place new songs, or ``None`` if no layout was built."""
        with map_persistence_exceptions(self._session):
            basis = self._session.execute(
                select(_LAYOUT.c.basis).where(_LAYOUT.c.backbone_id == backbone)
            ).scalar_one_or_none()
            return None if basis is None else bytes(basis)

    def stamp(self, backbone: str) -> tuple[int, int] | None:
        """``(revision, points)`` of *backbone*'s layout: changes whenever its set of points changes; ``None`` if none."""
        with map_persistence_exceptions(self._session):
            row = self._session.execute(
                select(
                    _LAYOUT.c.revision,
                    select(func.count()).select_from(_POINT).where(_POINT.c.backbone_id == backbone).scalar_subquery(),
                ).where(_LAYOUT.c.backbone_id == backbone)
            ).first()
            return None if row is None else (int(row[0]), int(row[1]))

    def counts(self, backbone: str) -> LayoutCounts:
        """Points stored for *backbone*, and cold vectors with no point yet."""
        with map_persistence_exceptions(self._session):
            points = self._session.execute(
                select(func.count()).select_from(_POINT).where(_POINT.c.backbone_id == backbone)
            ).scalar_one()
            missing = self._session.execute(
                select(func.count())
                .select_from(_EMBEDDING)
                .outerjoin(_POINT, (_POINT.c.song_id == _EMBEDDING.c.song_id) & (_POINT.c.backbone_id == backbone))
                .where(*_cold(backbone), _POINT.c.song_id.is_(None))
            ).scalar_one()
            return LayoutCounts(points=int(points), without_point=int(missing))

    def list_points(self, backbone: str) -> LayoutPoints:
        """Every point of *backbone*'s layout in library-UUID, path order, with the revision they belong to."""
        with map_persistence_exceptions(self._session):
            revision = self._session.execute(
                select(_LAYOUT.c.revision).where(_LAYOUT.c.backbone_id == backbone)
            ).scalar_one_or_none()
            if revision is None:
                return LayoutPoints(songs=(), places=_places([]), revision=0)
            stmt = (
                select(_LIBRARY.c.library_uuid, _SONG.c.normalized_path, *_PLACE)
                .select_from(
                    _POINT.join(_SONG, _POINT.c.song_id == _SONG.c.id).join(
                        _LIBRARY, _SONG.c.library_id == _LIBRARY.c.id
                    )
                )
                .where(_POINT.c.backbone_id == backbone)
                .order_by(_LIBRARY.c.library_uuid, _SONG.c.normalized_path)
            )
            libraries: dict[str, LibraryIdentity] = {}
            songs: list[SongIdentity] = []
            rows: list[Sequence[float]] = []
            for library_uuid, path, *place in self._session.execute(stmt):
                library = libraries.setdefault(library_uuid, LibraryIdentity(library_uuid=library_uuid))
                songs.append(SongIdentity(library=library, normalized_path=path))
                rows.append(place)
            return LayoutPoints(songs=tuple(songs), places=_places(rows), revision=int(revision))

    def pending_vectors(self, backbone: str, limit: int) -> PendingVectors:
        """Up to *limit* cold vectors of *backbone* that have no point, with their songs (float32)."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_LIBRARY.c.library_uuid, _SONG.c.normalized_path, func.halfvec_send(_EMBEDDING.c.embedding))
                .select_from(
                    _EMBEDDING.join(_SONG, _EMBEDDING.c.song_id == _SONG.c.id)
                    .join(_LIBRARY, _SONG.c.library_id == _LIBRARY.c.id)
                    .outerjoin(_POINT, (_POINT.c.song_id == _EMBEDDING.c.song_id) & (_POINT.c.backbone_id == backbone))
                )
                .where(*_cold(backbone), _POINT.c.song_id.is_(None))
                .order_by(_EMBEDDING.c.song_id)
                .limit(limit)
            )
            libraries: dict[str, LibraryIdentity] = {}
            songs: list[SongIdentity] = []
            rows: list[np.ndarray] = []
            for library_uuid, path, payload in self._session.execute(stmt):
                library = libraries.setdefault(library_uuid, LibraryIdentity(library_uuid=library_uuid))
                songs.append(SongIdentity(library=library, normalized_path=path))
                rows.append(np.frombuffer(bytes(payload), dtype=">f2", offset=4))
            vectors = np.stack(rows).astype(np.float32) if rows else np.zeros((0, 0), dtype=np.float32)
            return PendingVectors(songs=tuple(songs), vectors=vectors)

    # ── writes ──────────────────────────────────────────────────

    def replace_layout(
        self, record: LayoutRecord, basis: bytes, songs: Sequence[SongIdentity], places: MapPlaces
    ) -> LayoutRecord:
        """Store *record*, its *basis* and the points *places* (one row per song) as *backbone*'s whole layout.

        The old layout and its points go in the same transaction, so a reader sees the old map or the new one.
        The stored revision is one above the old one. Songs that no longer exist are skipped.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                old = self._session.execute(
                    select(_LAYOUT.c.revision).where(_LAYOUT.c.backbone_id == record.backbone)
                ).scalar_one_or_none()
                revision = (int(old) if old is not None else 0) + 1
                self._session.execute(delete(_LAYOUT).where(_LAYOUT.c.backbone_id == record.backbone))
                self._session.execute(
                    pg_insert(_LAYOUT).values(
                        backbone_id=record.backbone,
                        algorithm=record.algorithm,
                        params=record.params,
                        basis=basis,
                        origin_x=record.origin_x,
                        origin_y=record.origin_y,
                        scale=record.scale,
                        space_origin_x=record.space_origin[0],
                        space_origin_y=record.space_origin[1],
                        space_origin_z=record.space_origin[2],
                        space_scale=record.space_scale,
                        built_count=record.built_count,
                        placed_count=0,
                        vector_count=record.vector_count,
                        vector_updated_ms=record.vector_updated_ms,
                        built_at_ms=record.built_at_ms,
                        revision=revision,
                    )
                )
                self._insert_points(record.backbone, songs, places)
            self._session.commit()
            return replace(record, placed_count=0, revision=revision)

    def add_points(
        self,
        backbone: str,
        songs: Sequence[SongIdentity],
        places: MapPlaces,
        *,
        vector_count: int,
        vector_updated_ms: int,
    ) -> int:
        """Place *songs* on *backbone*'s existing layout; returns how many points were added.

        Existing points never move. The layout's placed count, vector signature and revision are updated
        in the same transaction. Songs that no longer exist are skipped.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                added = self._insert_points(backbone, songs, places)
                self._session.execute(
                    update(_LAYOUT)
                    .where(_LAYOUT.c.backbone_id == backbone)
                    .values(
                        placed_count=_LAYOUT.c.placed_count + added,
                        vector_count=vector_count,
                        vector_updated_ms=vector_updated_ms,
                        revision=_LAYOUT.c.revision + 1,
                    )
                )
            self._session.commit()
            return added

    def delete_layouts(self) -> None:
        """Drop every layout and its points (the songs they describe are gone)."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_LAYOUT))
            self._session.commit()

    def _insert_points(self, backbone: str, songs: Sequence[SongIdentity], places: MapPlaces) -> int:
        """Insert points for *songs* (skipping ones with no song row); returns how many were inserted."""
        columns = np.column_stack([places.plane, places.space]).astype(float)
        by_uuid: dict[str, list[int]] = {}
        for position, song in enumerate(songs):
            by_uuid.setdefault(song.library.library_uuid, []).append(position)
        added = 0
        for library_uuid, positions in by_uuid.items():
            for start in range(0, len(positions), POINT_WRITE_BATCH):
                chunk = positions[start : start + POINT_WRITE_BATCH]
                ids = {
                    path: int(song_id)
                    for song_id, path in self._session.execute(
                        select(_SONG.c.id, _SONG.c.normalized_path)
                        .select_from(_SONG.join(_LIBRARY, _SONG.c.library_id == _LIBRARY.c.id))
                        .where(
                            _LIBRARY.c.library_uuid == library_uuid,
                            _SONG.c.normalized_path.in_([songs[i].normalized_path for i in chunk]),
                        )
                    )
                }
                rows = [
                    {
                        "song_id": ids[songs[i].normalized_path],
                        "backbone_id": backbone,
                        **dict(zip(_PLACE_NAMES, columns[i].tolist(), strict=True)),
                    }
                    for i in chunk
                    if songs[i].normalized_path in ids
                ]
                if rows:
                    result = self._session.execute(pg_insert(_POINT).values(rows).on_conflict_do_nothing())
                    added += int(result.rowcount)  # type: ignore[attr-defined]
        return added
