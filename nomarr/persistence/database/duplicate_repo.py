"""DuplicateRepository: SQL behind Curate > Duplicates (evidence queries and reviewed pairs)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.db_batches import FINGERPRINT_PREFIX_CHARS, SONG_RESOLVE_BATCH
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_duplicate_dismissal import SongDuplicateDismissal
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from sqlalchemy.orm import Session, scoped_session

_S = cast("Table", Song.__table__)
_TAGS = cast("Table", Tag.__table__)
_ST = cast("Table", SongTag.__table__)
_D = cast("Table", SongDuplicateDismissal.__table__)

#: One song as storage knows it: ``(library_id, normalized_path)``.
SongKey = tuple[int, str]


def _chunks[T](items: Sequence[T], size: int) -> Iterable[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class DuplicateRepository:
    """Reads the evidence of duplicates and stores reviewed pairs. Songs go in and out as storage keys."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    def recording_groups(self, tag_name: str) -> list[list[SongKey]]:
        """Songs sharing one value of the recording-ID tag, one list per value (2 or more songs)."""
        stmt = (
            select(func.array_agg(_ST.c.song_id))
            .select_from(_ST.join(_TAGS, _TAGS.c.id == _ST.c.tag_id))
            .where(_TAGS.c.namespace == "default", _TAGS.c.name == tag_name)
            .group_by(_TAGS.c.id)
            .having(func.count() > 1)
        )
        with map_persistence_exceptions(self._session):
            groups = [list(row[0]) for row in self._session.execute(stmt)]
        return self._keys_of_groups(groups)

    def fingerprint_groups(self) -> list[list[SongKey]]:
        """Songs with an identical audio fingerprint, one list per fingerprint (2 or more songs).

        Candidates are grouped on a prefix of the fingerprint (cheap), then compared whole.
        """
        prefix = func.left(_S.c.chromaprint, FINGERPRINT_PREFIX_CHARS)
        stmt = (
            select(func.array_agg(_S.c.id))
            .where(_S.c.chromaprint.is_not(None), _S.c.chromaprint != "")
            .group_by(prefix)
            .having(func.count() > 1)
        )
        with map_persistence_exceptions(self._session):
            candidates = [list(row[0]) for row in self._session.execute(stmt)]
            flat = [song_id for group in candidates for song_id in group]
            digest: dict[int, str] = {}
            for chunk in _chunks(flat, SONG_RESOLVE_BATCH):
                rows = self._session.execute(select(_S.c.id, func.md5(_S.c.chromaprint)).where(_S.c.id.in_(chunk)))
                digest.update({int(r[0]): str(r[1]) for r in rows})
        exact: list[list[int]] = []
        for group in candidates:
            by_digest: dict[str, list[int]] = {}
            for song_id in group:
                by_digest.setdefault(digest[song_id], []).append(song_id)
            exact.extend(ids for ids in by_digest.values() if len(ids) > 1)
        return self._keys_of_groups(exact)

    def _keys_of_groups(self, groups: list[list[int]]) -> list[list[SongKey]]:
        flat = sorted({i for group in groups for i in group})
        key_of: dict[int, SongKey] = {}
        with map_persistence_exceptions(self._session):
            for chunk in _chunks(flat, SONG_RESOLVE_BATCH):
                rows = self._session.execute(
                    select(_S.c.id, _S.c.library_id, _S.c.normalized_path).where(_S.c.id.in_(chunk))
                )
                key_of.update({int(r[0]): (int(r[1]), str(r[2])) for r in rows})
        return [[key_of[i] for i in group if i in key_of] for group in groups]

    def song_facts(self, keys: Sequence[SongKey], recording_tag: str) -> dict[SongKey, dict[str, Any]]:
        """What the list shows for each song: path, size, length, title, artist, album, recording ID."""

        def first_value(name: str, song_id: Any) -> Any:
            return (
                select(func.min(_TAGS.c.value))
                .select_from(_ST.join(_TAGS, _TAGS.c.id == _ST.c.tag_id))
                .where(_ST.c.song_id == song_id, _TAGS.c.namespace == "default", _TAGS.c.name == name)
                .scalar_subquery()
            )

        facts: dict[SongKey, dict[str, Any]] = {}
        with map_persistence_exceptions(self._session):
            for chunk in _chunks(list(keys), SONG_RESOLVE_BATCH):
                stmt = select(
                    _S.c.library_id,
                    _S.c.normalized_path,
                    _S.c.path,
                    _S.c.file_size,
                    _S.c.duration_seconds,
                    first_value("title", _S.c.id),
                    first_value("artist", _S.c.id),
                    first_value("album", _S.c.id),
                    first_value(recording_tag, _S.c.id),
                ).where(tuple_(_S.c.library_id, _S.c.normalized_path).in_(list(chunk)))
                for r in self._session.execute(stmt):
                    facts[(int(r[0]), str(r[1]))] = {
                        "path": str(r[2]),
                        "file_size": int(r[3] or 0),
                        "duration_seconds": float(r[4]) if r[4] is not None else None,
                        "title": r[5] or "",
                        "artist": r[6] or "",
                        "album": r[7] or "",
                        "recording_id": r[8],
                    }
        return facts

    def _ids(self, keys: Sequence[SongKey]) -> dict[SongKey, int]:
        found: dict[SongKey, int] = {}
        for chunk in _chunks(list(keys), SONG_RESOLVE_BATCH):
            rows = self._session.execute(
                select(_S.c.id, _S.c.library_id, _S.c.normalized_path).where(
                    tuple_(_S.c.library_id, _S.c.normalized_path).in_(list(chunk))
                )
            )
            found.update({(int(r[1]), str(r[2])): int(r[0]) for r in rows})
        return found

    def dismissed_pairs(self, keys: Sequence[SongKey]) -> set[frozenset[SongKey]]:
        """Reviewed pairs ("keep both") among *keys*."""
        with map_persistence_exceptions(self._session):
            ids = self._ids(keys)
            key_of = {v: k for k, v in ids.items()}
            pairs: set[frozenset[SongKey]] = set()
            for chunk in _chunks(sorted(key_of), SONG_RESOLVE_BATCH):
                rows = self._session.execute(select(_D.c.song_a_id, _D.c.song_b_id).where(_D.c.song_a_id.in_(chunk)))
                for a, b in rows:
                    if int(a) in key_of and int(b) in key_of:
                        pairs.add(frozenset({key_of[int(a)], key_of[int(b)]}))
        return pairs

    def dismiss_pairs(self, pairs: Sequence[tuple[SongKey, SongKey]]) -> int:
        """Record reviewed pairs; returns how many were new."""
        with map_persistence_exceptions(self._session):
            ids = self._ids([k for pair in pairs for k in pair])
            rows = [
                {"song_a_id": min(ids[a], ids[b]), "song_b_id": max(ids[a], ids[b]), "created_at": now_ms().value}
                for a, b in pairs
                if a in ids and b in ids and ids[a] != ids[b]
            ]
            if not rows:
                return 0
            stmt = pg_insert(_D).values(rows).on_conflict_do_nothing().returning(_D.c.song_a_id)
            added = len(self._session.execute(stmt).all())
            self._session.commit()
        return added

    def forget_dismissals(self, keys: Sequence[SongKey]) -> int:
        """Take back the reviewed pairs that involve any of *keys* (used by "show again")."""
        with map_persistence_exceptions(self._session):
            ids = list(self._ids(keys).values())
            if not ids:
                return 0
            result = self._session.execute(_D.delete().where(or_(_D.c.song_a_id.in_(ids), _D.c.song_b_id.in_(ids))))
            self._session.commit()
            return int(result.rowcount or 0)  # type: ignore[attr-defined]


__all__ = ["DuplicateRepository", "SongKey"]
