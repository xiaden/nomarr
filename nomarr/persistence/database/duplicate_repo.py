"""DuplicateRepository: SQL behind Curate > Duplicates (evidence queries and reviewed pairs)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.db_batches import DISMISSAL_INSERT_BATCH, FINGERPRINT_PREFIX_CHARS, SONG_RESOLVE_BATCH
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

        facts: dict[SongKey, dict[str, Any]] = {}
        with map_persistence_exceptions(self._session):
            key_of = {song_id: key for key, song_id in self._ids(keys).items()}
            for chunk in _chunks(sorted(key_of), SONG_RESOLVE_BATCH):
                values: dict[int, dict[str, str]] = {}
                tags = (
                    select(_ST.c.song_id, _TAGS.c.name, func.min(_TAGS.c.value))
                    .select_from(_ST.join(_TAGS, _TAGS.c.id == _ST.c.tag_id))
                    .where(
                        _ST.c.song_id.in_(chunk),
                        _TAGS.c.namespace == "default",
                        _TAGS.c.name.in_(["title", "artist", "album", recording_tag]),
                    )
                    .group_by(_ST.c.song_id, _TAGS.c.name)
                )
                for song_id, name, value in self._session.execute(tags):
                    values.setdefault(int(song_id), {})[str(name)] = str(value)
                rows = select(_S.c.id, _S.c.path, _S.c.file_size, _S.c.duration_seconds).where(_S.c.id.in_(chunk))
                for r in self._session.execute(rows):
                    tag = values.get(int(r[0]), {})
                    facts[key_of[int(r[0])]] = {
                        "path": str(r[1]),
                        "file_size": int(r[2] or 0),
                        "duration_seconds": float(r[3]) if r[3] is not None else None,
                        "title": tag.get("title", ""),
                        "artist": tag.get("artist", ""),
                        "album": tag.get("album", ""),
                        "recording_id": tag.get(recording_tag),
                    }
        return facts

    def _ids(self, keys: Sequence[SongKey]) -> dict[SongKey, int]:
        """Storage ids of *keys*, one library at a time.

        A list of (library, path) pairs is compared pair by pair with every song once it is long:
        5,000 pairs of a 46,500-song library ran over 40 s, the same paths of one library 0.2 s.
        """
        paths: dict[int, list[str]] = {}
        for library_id, path in dict.fromkeys(keys):
            paths.setdefault(library_id, []).append(path)
        found: dict[SongKey, int] = {}
        for library_id, wanted in paths.items():
            for chunk in _chunks(wanted, SONG_RESOLVE_BATCH):
                rows = self._session.execute(
                    select(_S.c.id, _S.c.normalized_path).where(
                        _S.c.library_id == library_id, _S.c.normalized_path.in_(chunk)
                    )
                )
                found.update({(library_id, str(r[1])): int(r[0]) for r in rows})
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
            added = 0
            for batch in _chunks(rows, DISMISSAL_INSERT_BATCH):
                stmt = pg_insert(_D).values(batch).on_conflict_do_nothing().returning(_D.c.song_a_id)
                added += len(self._session.execute(stmt).all())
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
