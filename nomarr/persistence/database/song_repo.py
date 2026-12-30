"""SongRepository — CRUD and domain queries for the ``songs`` table.

Uses shared persistence primitives for simple lookups and direct SQLAlchemy Core for
filtered queries, batch operations, and maintenance methods.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Integer, Table, and_, case, delete, func, literal, null, or_, select, update
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.db_batches import SONG_RESOLVE_BATCH
from nomarr.helpers.constants.format_conversion import DISMISSED_SUFFIX, NO_BETTER_COPY_SUFFIX
from nomarr.helpers.constants.lidarr_limits import REQUEST_TAKEN_IN, REQUESTS_SENDABLE, REQUESTS_SENT
from nomarr.helpers.constants.seasons import MARK_CONFIRMED, MARK_REJECTED, SOURCE_USER
from nomarr.helpers.dto.repo_dto import ChromaprintSongRows, SongRow
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.lidarr_request import LidarrRequest
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.album_folder import folder_of
from nomarr.persistence.sql.exceptions import map_persistence_exceptions
from nomarr.persistence.sql.flagged_songs import flag_reason, flagged_songs
from nomarr.persistence.sql.primitives import (
    delete_by_key,
    select_by_key,
    update_by_field,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, scoped_session

_T = cast("Table", Song.__table__)
_TAGS = cast("Table", Tag.__table__)
_SONG_TAGS = cast("Table", SongTag.__table__)
_LIBRARIES = cast("Table", Library.__table__)
_REQUESTS = cast("Table", LidarrRequest.__table__)
_SOURCES_PER_STATEMENT = 500  # recorded sources one reason update names
# Columns an upsert of an existing song never overwrites: its key, when Nomarr first saw
# it, its audio fingerprint and the time it was last tagged. A rescan of a modified file
# re-reads only its tags, so the stored fingerprint still describes its audio;
# fingerprints are written only by ``set_chromaprint`` and the tag time only by the
# tag-write path (a scan entry carries none, so overwriting would blank it).
_KEEP_ON_RESCAN = frozenset({"library_id", "path", "created_at", "chromaprint", "last_tagged_at"})


def _row_to_dto(row: Row) -> SongRow:
    """Convert a SQLAlchemy ``Row`` to a ``SongRow`` TypedDict."""
    m = row._mapping
    return SongRow(
        id=m["id"],
        library_id=m["library_id"],
        folder_id=m["folder_id"],
        path=m["path"],
        normalized_path=m["normalized_path"],
        file_size=m["file_size"],
        modified_time=m["modified_time"],
        duration_seconds=m["duration_seconds"],
        chromaprint=m["chromaprint"],
        needs_tagging=bool(m["needs_tagging"]),
        tagged=bool(m["tagged"]),
        calibration_hash=m["calibration_hash"],
        write_claimed_by=m["write_claimed_by"],
        last_tagged_at=m["last_tagged_at"],
        scanned_at=m["scanned_at"],
        created_at=m["created_at"],
    )


class SongRepository:
    """Repository for the ``songs`` table."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    # ── basic CRUD ──────────────────────────────────────────────

    def get_song(self, song_id: int) -> SongRow | None:
        """Fetch a single song by primary key."""
        with map_persistence_exceptions(self._session):
            row = select_by_key(_T, song_id, session=self._session)
            return _row_to_dto(row) if row else None

    def get_song_by_path(self, path: str, library_id: int) -> SongRow | None:
        """Fetch a song by path within a specific library."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(_T.c.path == path, _T.c.library_id == library_id)
            result = self._session.execute(stmt)
            row = result.fetchone()
            return _row_to_dto(row) if row else None

    def get_song_by_path_unscoped(self, path: str) -> SongRow | None:
        """Fetch a song by path when it is unique across all libraries.

        An unscoped lookup is used by path-based deletion.  Returning an
        arbitrary row when libraries contain the same relative path could
        delete the wrong song, so ambiguous matches are treated as missing.
        """
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(_T.c.path == path).order_by(_T.c.id).limit(2)
            result = self._session.execute(stmt)
            rows = result.all()
            return _row_to_dto(rows[0]) if len(rows) == 1 else None

    def get_song_by_normalized_path(self, library_id: int, normalized_path: str) -> SongRow | None:
        """Fetch a song by normalized path within a specific library."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(
                _T.c.library_id == library_id,
                _T.c.normalized_path == normalized_path,
            )
            result = self._session.execute(stmt)
            row = result.fetchone()
            return _row_to_dto(row) if row else None

    def get_conversion(self, library_id: int, normalized_path: str) -> tuple[str | None, str | None] | None:
        """``(conversion_source, reacquire_reason)`` for one song; ``None`` when the song is unknown."""
        with map_persistence_exceptions(self._session):
            row = self._session.execute(
                select(_T.c.conversion_source, _T.c.reacquire_reason).where(
                    _T.c.library_id == library_id, _T.c.normalized_path == normalized_path
                )
            ).first()
            return (row[0], row[1]) if row is not None else None

    def set_conversion(
        self, library_id: int, normalized_path: str, *, source: str | None, reacquire: str | None
    ) -> bool:
        """Store one song's conversion record; ``False`` when the song is unknown."""
        stmt = (
            update(_T)
            .where(_T.c.library_id == library_id, _T.c.normalized_path == normalized_path)
            .values(conversion_source=source, reacquire_reason=reacquire)
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(stmt)
            self._session.commit()
            return bool(result.rowcount)  # type: ignore[attr-defined]

    def set_conversion_if_unset(
        self, library_id: int, normalized_path: str, *, source: str, reacquire: str | None
    ) -> bool:
        """Store a first assessment; ``False`` when the song is unknown or already has a source record."""
        stmt = (
            update(_T)
            .where(
                _T.c.library_id == library_id,
                _T.c.normalized_path == normalized_path,
                _T.c.conversion_source.is_(None),
            )
            .values(conversion_source=source, reacquire_reason=reacquire)
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(stmt)
            self._session.commit()
            return bool(result.rowcount)  # type: ignore[attr-defined]

    def set_conversions_if_unset(self, records: dict[int, tuple[str, str | None]]) -> None:
        """Store first assessments for many songs in ONE statement (``song_id -> (source, reason)``).

        Songs that already have a source record keep it. UoW-safe: never commits internally.
        """
        if not records:
            return
        stmt = (
            update(_T)
            .where(_T.c.id.in_(list(records)), _T.c.conversion_source.is_(None))
            .values(
                conversion_source=case({song_id: record[0] for song_id, record in records.items()}, value=_T.c.id),
                reacquire_reason=case({song_id: record[1] for song_id, record in records.items()}, value=_T.c.id),
            )
        )
        self._session.execute(stmt)

    def dismiss_reacquire(self, library_id: int, normalized_path: str) -> list[str]:
        """Mark one flagged song dismissed (its source record ends in the dismissed mark, no reason); its path if changed."""
        return self._dismiss(_T.c.library_id == library_id, _T.c.normalized_path == normalized_path)

    def dismiss_reacquire_album(self, library_id: int, normalized_path: str) -> list[str]:
        """Mark every flagged song in the folder of *normalized_path* dismissed; the paths of the songs changed."""
        return self._dismiss(
            _T.c.library_id == library_id,
            folder_of(_T.c.normalized_path) == folder_of(literal(normalized_path)),
        )

    def _dismiss(self, *where: Any) -> list[str]:
        stmt = (
            update(_T)
            .where(*where, _T.c.reacquire_reason.is_not(None))
            .values(conversion_source=_T.c.conversion_source + DISMISSED_SUFFIX, reacquire_reason=None)
            .returning(_T.c.normalized_path)
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                paths = list(self._session.execute(stmt).scalars())
            self._session.commit()
            return paths

    def list_conversion_groups(self) -> list[tuple[str, str | None]]:
        """Every distinct ``(conversion_source, reacquire_reason)`` pair that songs hold, one row each."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_T.c.conversion_source, _T.c.reacquire_reason)
                .where(_T.c.conversion_source.is_not(None))
                .group_by(_T.c.conversion_source, _T.c.reacquire_reason)
            )
            return [(row[0], row[1]) for row in self._session.execute(stmt)]

    def list_left_out_groups(self) -> list[tuple[str, int]]:
        """``(conversion_source, songs)`` for each distinct source record marked "no better copy" and not dismissed."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_T.c.conversion_source, func.count())
                .where(_T.c.conversion_source.endswith(NO_BETTER_COPY_SUFFIX, autoescape=True))
                .group_by(_T.c.conversion_source)
            )
            return [(str(row[0]), int(row[1])) for row in self._session.execute(stmt)]

    def apply_reacquire_reasons(self, reasons: Mapping[str, str | None]) -> int:
        """Give every song whose source record is a key of *reasons* that reason; returns the songs changed.

        One statement per reason (and per ``_SOURCES_PER_STATEMENT`` sources), in one transaction.
        """
        by_reason: dict[str | None, list[str]] = {}
        for source, reason in reasons.items():
            by_reason.setdefault(reason, []).append(source)
        changed = 0
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                for reason, sources in by_reason.items():
                    for start in range(0, len(sources), _SOURCES_PER_STATEMENT):
                        stmt = (
                            update(_T)
                            .where(
                                _T.c.conversion_source.in_(sources[start : start + _SOURCES_PER_STATEMENT]),
                                _T.c.reacquire_reason.is_distinct_from(reason),
                            )
                            .values(reacquire_reason=reason)
                        )
                        changed += int(self._session.execute(stmt).rowcount)  # type: ignore[attr-defined]
            self._session.commit()
        return changed

    def list_reacquire(
        self, limit_albums: int, *, offset: int = 0, reason: str | None = None, search: str = ""
    ) -> list[dict[str, Any]]:
        """Flagged songs by album with what the re-acquire list shows, in one statement.

        Per reason, the *limit_albums* albums after the first *offset*, ordered by folder and
        library; an album is the folder its songs lie in (``folder_of``) and holds the songs
        flagged for that reason. Only *reason* and *search* when given (see ``flagged_songs``).
        Each row is one song: ``library_id``, ``normalized_path``, ``path``, ``reason``, ``source``,
        ``folder``, ``title``, ``artist``, ``album`` (the smallest value when a song has several),
        ``outcome`` and ``detail`` of the song's own request (``None`` when never sent), and the
        reason's ``total_albums``, ``total_songs``, ``sendable_albums`` and ``sendable_songs``
        (what can be sent to Lidarr: never sent, or sent without success).
        """
        can_send = or_(_REQUESTS.c.outcome.is_(None), _REQUESTS.c.outcome.in_(REQUESTS_SENDABLE))
        flagged = (
            select(
                _T.c.id,
                _T.c.library_id,
                _T.c.normalized_path,
                _T.c.path,
                flag_reason().label("reason"),
                _T.c.conversion_source.label("source"),
                _REQUESTS.c.outcome,
                _REQUESTS.c.detail,
                folder_of(_T.c.normalized_path).label("folder"),
                can_send.label("can_send"),
            )
            .select_from(
                _T.join(_LIBRARIES, _LIBRARIES.c.id == _T.c.library_id).outerjoin(
                    _REQUESTS,
                    and_(
                        _REQUESTS.c.library_uuid == _LIBRARIES.c.library_uuid,
                        _REQUESTS.c.normalized_path == _T.c.normalized_path,
                        _REQUESTS.c.outcome != REQUEST_TAKEN_IN,  # evidence for the next measurement, not a send
                    ),
                )
            )
            .where(*flagged_songs(reason, search))
            .cte("flagged")
        )
        album_key = (flagged.c.reason, flagged.c.library_id, flagged.c.folder)
        counted = (
            select(
                *album_key,
                func.count().label("songs"),
                func.count().filter(flagged.c.can_send).label("songs_to_send"),
                # Nothing under way, and not simply on its way already with songs nobody sent by name.
                and_(
                    func.count().filter(~flagged.c.can_send, flagged.c.outcome.not_in(REQUESTS_SENT)) == 0,
                    or_(
                        func.count().filter(flagged.c.outcome.in_(REQUESTS_SENDABLE)) > 0,
                        func.count().filter(flagged.c.outcome.in_(REQUESTS_SENT)) == 0,
                    ),
                ).label("can_send"),
            )
            .group_by(*album_key)
            .subquery("counted")
        )
        ranked = select(
            counted.c.reason,
            counted.c.library_id,
            counted.c.folder,
            func.row_number()
            .over(partition_by=counted.c.reason, order_by=(counted.c.folder, counted.c.library_id))
            .label("rank"),
            sql_cast(func.count().over(partition_by=counted.c.reason), Integer).label("total_albums"),
            sql_cast(func.sum(counted.c.songs).over(partition_by=counted.c.reason), Integer).label("total_songs"),
            sql_cast(func.count().filter(counted.c.can_send).over(partition_by=counted.c.reason), Integer).label(
                "sendable_albums"
            ),
            sql_cast(
                func.coalesce(
                    func.sum(counted.c.songs_to_send).filter(counted.c.can_send).over(partition_by=counted.c.reason), 0
                ),
                Integer,
            ).label("sendable_songs"),
        ).subquery("ranked")

        def first_value(name: str) -> Any:
            smallest = (
                select(func.min(_TAGS.c.value))
                .select_from(_SONG_TAGS.join(_TAGS, _TAGS.c.id == _SONG_TAGS.c.tag_id))
                .where(_SONG_TAGS.c.song_id == flagged.c.id, _TAGS.c.namespace == "default", _TAGS.c.name == name)
                .scalar_subquery()
            )
            return func.coalesce(smallest, "").label(name)

        stmt = (
            select(
                flagged.c.library_id,
                flagged.c.normalized_path,
                flagged.c.path,
                flagged.c.reason,
                flagged.c.source,
                flagged.c.outcome,
                flagged.c.detail,
                flagged.c.folder,
                ranked.c.total_albums,
                ranked.c.total_songs,
                ranked.c.sendable_albums,
                ranked.c.sendable_songs,
                first_value("title"),
                first_value("artist"),
                first_value("album"),
            )
            .select_from(
                flagged.join(
                    ranked,
                    and_(
                        ranked.c.reason == flagged.c.reason,
                        ranked.c.library_id == flagged.c.library_id,
                        ranked.c.folder == flagged.c.folder,
                    ),
                )
            )
            .where(ranked.c.rank > offset, ranked.c.rank <= offset + limit_albums)
            .order_by(flagged.c.reason, flagged.c.folder, flagged.c.library_id, flagged.c.normalized_path)
        )
        with map_persistence_exceptions(self._session):
            return [dict(r._mapping) for r in self._session.execute(stmt)]

    def upsert_songs_for_library(
        self,
        library_id: int,
        payloads: list[dict[str, Any]],
        *,
        commit: bool = True,
    ) -> list[int]:
        """Batch upsert songs for a single library.

        Each payload must contain at least ``path``. The ``library_id`` is
        forced to the supplied value. ``commit=False`` is used only by the
        repository-owned typed batch intent so the song row and its initial
        state assignments share one transaction.
        """
        with map_persistence_exceptions(self._session):
            if not payloads:
                return []
            with self._session.begin_nested():
                created_at = now_ms().value
                rows_data = [
                    {**p, "library_id": library_id, "created_at": p.get("created_at", created_at)} for p in payloads
                ]
                columns = set().union(*(row.keys() for row in rows_data))
                rows_data = [{column: row.get(column) for column in columns} for row in rows_data]
                insert_stmt = pg_insert(_T).values(rows_data)
                set_clause: dict[str, Any] = {
                    col: insert_stmt.excluded[col] for col in columns if col not in _KEEP_ON_RESCAN
                }
                if "duration_seconds" in set_clause:
                    # Most scan entries have no duration. An unchanged file keeps the stored one; a changed
                    # file's is of the old file, so it goes and reading the tags fills in the new one.
                    set_clause["duration_seconds"] = case(
                        (
                            and_(
                                insert_stmt.excluded.file_size == _T.c.file_size,
                                insert_stmt.excluded.modified_time == _T.c.modified_time,
                            ),
                            func.coalesce(insert_stmt.excluded.duration_seconds, _T.c.duration_seconds),
                        ),
                        else_=insert_stmt.excluded.duration_seconds,
                    )
                stmt = insert_stmt.on_conflict_do_update(
                    constraint="uq_songs_library_path",
                    set_=set_clause,
                ).returning(_T.c.id)
                result = self._session.execute(stmt)
                ids = [int(row[0]) for row in result.all()]
            if commit:
                self._session.commit()
            return ids

    def update_song_calibration_hashes(self, hashes_by_song: dict[int, str]) -> int:
        """Set calibration hashes for resolved songs in one repository transaction."""
        if not hashes_by_song:
            return 0
        stmt = (
            update(_T)
            .where(_T.c.id.in_(list(hashes_by_song)))
            .values(calibration_hash=case(hashes_by_song, value=_T.c.id))
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(stmt)
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]

    def set_modified_time_by_locator(
        self, library_id: int, normalized_path: str, value: int, *, file_size: int | None = None
    ) -> str:
        """Monotonically write modified time for one private locator.

        *file_size*, when given, is written with it in the same transaction unless
        the time is stale or the locator is missing: the scanner skips a file only
        when both match, so a tag write that changes the size must store both.
        """
        also = None if file_size is None else {"file_size": file_size}
        return self._set_monotonic_scalar(library_id, normalized_path, "modified_time", value, also=also)

    def set_last_tagged_by_locator(self, library_id: int, normalized_path: str, value: int) -> str:
        """Monotonically write last-tagged time for one private locator."""
        return self._set_monotonic_scalar(library_id, normalized_path, "last_tagged_at", value)

    def _set_monotonic_scalar(
        self, library_id: int, normalized_path: str, field: str, value: int, *, also: dict[str, Any] | None = None
    ) -> str:
        """Apply one monotonic scalar update in a repository-owned transaction.

        *also* holds plain column values written with an ``UPDATED`` or ``UNCHANGED``
        value, never with a stale one.

        The locator read and conditional update share one savepoint and one commit.
        In particular, no early commit is performed for a missing, stale, or
        unchanged value: the transaction is closed uniformly, and any failure
        invalidates the scoped session before the error reaches the facade.
        """
        try:
            with map_persistence_exceptions(self._session):
                with self._session.begin_nested():
                    column = getattr(_T.c, field)
                    row = self._session.execute(
                        select(column).where(_T.c.library_id == library_id, _T.c.normalized_path == normalized_path)
                    ).first()
                    if row is None:
                        outcome = "MISSING_LOCATOR"
                    else:
                        current = row[0]
                        if current is not None and value < current:
                            outcome = "STALE_VALUE"
                        elif current == value:
                            outcome = "UNCHANGED"
                            if also:
                                self._session.execute(
                                    update(_T)
                                    .where(_T.c.library_id == library_id, _T.c.normalized_path == normalized_path)
                                    .values(**also)
                                )
                        else:
                            result = self._session.execute(
                                update(_T)
                                .where(
                                    _T.c.library_id == library_id,
                                    _T.c.normalized_path == normalized_path,
                                    column == current,
                                )
                                .values(**{field: value, **(also or {})})
                            )
                            outcome = "UPDATED" if result.rowcount else "STALE_VALUE"  # type: ignore[attr-defined]
                self._session.commit()
                return outcome
        except BaseException:
            self._session.rollback()
            self._session.remove()
            raise

    def set_chromaprint_by_locator(
        self,
        library_id: int,
        normalized_path: str,
        value: str,
        *,
        expected_value: str | None,
        expected_absent: bool,
    ) -> str:
        """Guardedly replace a Chromaprint for one private locator."""
        try:
            with map_persistence_exceptions(self._session):
                with self._session.begin_nested():
                    current = self._session.execute(
                        select(_T.c.chromaprint).where(
                            _T.c.library_id == library_id, _T.c.normalized_path == normalized_path
                        )
                    ).first()
                    if current is None:
                        outcome = "MISSING_LOCATOR"
                    else:
                        old = current[0]
                        if (expected_absent and old is not None) or (
                            expected_value is not None and old != expected_value
                        ):
                            outcome = "STALE_VALUE"
                        elif old == value:
                            outcome = "UNCHANGED"
                        else:
                            result = self._session.execute(
                                update(_T)
                                .where(
                                    _T.c.library_id == library_id,
                                    _T.c.normalized_path == normalized_path,
                                    _T.c.chromaprint == old if old is not None else _T.c.chromaprint.is_(None),
                                )
                                .values(chromaprint=value)
                            )
                            outcome = "UPDATED" if result.rowcount else "STALE_VALUE"  # type: ignore[attr-defined]
                self._session.commit()
                return outcome
        except BaseException:
            self._session.rollback()
            self._session.remove()
            raise

    def update_song(self, song_id: int, fields: dict[str, Any]) -> None:
        """Update arbitrary fields on a song row."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                update_by_field(_T, "id", song_id, fields, session=self._session)
            self._session.commit()

    def move_song(self, library_id: int, source_normalized_path: str, fields: dict[str, Any]) -> bool:
        """Atomically relocate one song row from a source locator (ADR-048).

        Updates the destination ``path``/``normalized_path`` locators together
        with the full scan metadata (*fields*) in ONE ``UPDATE`` statement and
        ONE commit boundary, so either every supplied field is written or none
        is. The row is addressed by its **source locator**: the owning
        ``library_id`` (resolved privately by the facade) plus the row's current
        ``normalized_path`` — these source predicates live in the *same*
        ``WHERE`` clause as the update, so there is no separate SELECT/UPDATE race
        and no stable row-id or integer lookup. ``library_id`` is a private
        storage key resolved from the natural locator; it never crosses the
        public move facade. A move never inserts, deletes, or recreates a row, so
        Song associations (tags, state assignments, streams, embeddings) remain
        attached.

        A destination uniqueness conflict on ``(library_id, path)`` or
        ``(library_id, normalized_path)`` (the row's owning ``library_id`` is
        unchanged by a move) or any other persistence failure raises before the
        commit and rolls back the single statement, leaving the original row's
        locator and scan metadata unchanged.

        Args:
            library_id: Private storage id of the source locator's owning library
                (resolved from the natural library identity by the facade).
            source_normalized_path: The row's current (source) normalized path;
                the row is matched by this value.
            fields: Row columns to write (path, normalized_path, file_size,
                modified_time, duration_seconds, scanned_at).

        Returns:
            ``True`` when an existing source-locator row was updated, ``False``
            when no row exists for ``(library_id, source_normalized_path)`` (a
            stale/missing source). A ``False`` return writes nothing and never
            relocates or fabricates a different row.

        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                stmt = (
                    update(_T)
                    .where(_T.c.library_id == library_id, _T.c.normalized_path == source_normalized_path)
                    .values(**fields)
                    .returning(_T.c.id)
                )
                result = self._session.execute(stmt)
                updated = result.fetchone() is not None
            self._session.commit()
            return updated

    def update_song_stat_facts(self, song_id: int, modified_time: int, file_size: int) -> None:
        """Update a song's mtime and size inside a caller-owned unit of work."""
        self._session.execute(
            update(_T).where(_T.c.id == song_id).values(modified_time=modified_time, file_size=file_size)
        )

    def update_song_metadata_fields(self, song_id: int, fields: dict[str, Any]) -> None:
        """Update ONLY the supplied metadata-cache fields on a song row.

        Filters *fields* down to columns that actually exist on the ``songs``
        table and updates just those — no other columns are touched.  Per
        ADR-045 the songs table carries no embedded metadata-cache columns
        (artist/album/genres/year/... are derived from tags on read), so with
        the current schema this is a no-op unless a supplied key happens to
        name a real column.

        UoW-safe: runs on the caller's scoped session inside the surrounding
        unit of work and never commits internally — the unit owns the commit.
        """
        if not fields:
            return
        existing_columns = set(_T.c.keys())
        writable = {k: v for k, v in fields.items() if k in existing_columns}
        if not writable:
            return
        stmt = update(_T).where(_T.c.id == song_id).values(**writable)
        self._session.execute(stmt)

    def update_song_duration(self, song_id: int, duration_seconds: float) -> None:
        """Update duration inside a caller-owned unit of work."""
        self._session.execute(update(_T).where(_T.c.id == song_id).values(duration_seconds=duration_seconds))

    def set_duration_if_unset(self, song_id: int, duration_seconds: float) -> bool:
        """Set ``duration_seconds`` only when the row does not already have one.

        One-shot fill: never overwrites an existing duration.  Returns
        ``True`` when the value was written, ``False`` when the row already
        had a duration (or the song does not exist).

        UoW-safe: runs on the caller's scoped session inside the surrounding
        unit of work and never commits internally — the unit owns the commit.
        """
        stmt = (
            update(_T)
            .where(_T.c.id == song_id, _T.c.duration_seconds.is_(None))
            .values(duration_seconds=duration_seconds)
            .returning(_T.c.id)
        )
        result = self._session.execute(stmt)
        return result.fetchone() is not None

    def set_durations_if_unset(self, song_durations: dict[int, float]) -> None:
        """One-shot fill ``duration_seconds`` for many songs in ONE statement.

        *song_durations* maps ``song_id`` → ``duration_seconds``.  Only rows
        whose duration is currently NULL are updated (one-shot semantics —
        never overwrites an existing duration).  A single ``CASE`` expression
        assigns each song its own value, so the cost stays constant as the
        batch grows.

        UoW-safe: runs on the caller's scoped session inside the surrounding
        unit of work and never commits internally.
        """
        if not song_durations:
            return
        stmt = (
            update(_T)
            .where(_T.c.id.in_(list(song_durations)), _T.c.duration_seconds.is_(None))
            .values(duration_seconds=case(song_durations, value=_T.c.id))
        )
        self._session.execute(stmt)

    def update_song_metadata_fields_batch(self, fields_by_song: dict[int, dict[str, Any]]) -> None:
        """Update ONLY supplied metadata-cache fields across many songs.

        *fields_by_song* maps ``song_id`` → fields.  Supplied keys are filtered
        down to columns that actually exist on the ``songs`` table and only
        those are written (per ADR-045 the songs table has no embedded
        metadata-cache columns, so with the current schema this is a no-op).
        One ``CASE``-based UPDATE is emitted per distinct real column, keeping
        the statement count bounded (constant) as the batch grows.

        UoW-safe: runs on the caller's scoped session inside the surrounding
        unit of work and never commits internally.
        """
        if not fields_by_song:
            return
        existing_columns = set(_T.c.keys())
        # Distinct real columns supplied across the batch (cache fields are
        # filtered out here per ADR-045).
        columns_used: set[str] = set()
        for fields in fields_by_song.values():
            columns_used.update(k for k in fields if k in existing_columns)
        if not columns_used:
            return
        for col in columns_used:
            song_values = {sid: fields[col] for sid, fields in fields_by_song.items() if col in fields}
            stmt = update(_T).where(_T.c.id.in_(list(song_values))).values(**{col: case(song_values, value=_T.c.id)})
            self._session.execute(stmt)

    def kept_season_mark(self, song_id: int) -> dict[str, Any]:
        """The season columns of a song whose mark outlives its row: one a person confirmed, rejected or made.

        Empty for a song without a mark and for a suggestion, which the next seasonal scan makes again.
        """
        stmt = select(
            _T.c.season,
            _T.c.season_status,
            _T.c.season_source,
            _T.c.season_reason,
            _T.c.season_score,
            _T.c.season_decided_at,
        ).where(
            _T.c.id == song_id,
            or_(_T.c.season_status.in_((MARK_CONFIRMED, MARK_REJECTED)), _T.c.season_source == SOURCE_USER),
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).mappings().first()
        return dict(row) if row is not None else {}

    def delete_song_uncommitted(self, song_id: int) -> None:
        """Delete one song within a caller-owned unit of work."""
        delete_by_key(_T, song_id, session=self._session)

    def delete_song(self, song_id: int) -> None:
        """Delete a single song by primary key."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                delete_by_key(_T, song_id, session=self._session)
            self._session.commit()

    def delete_songs_by_paths(self, library_id: int, paths: list[str]) -> int:
        """Delete a library's songs whose physical ``path`` is in *paths*; return how many.

        One ``DELETE`` over ``uq_songs_library_path`` and one commit for the whole
        list, however long it is (callers chunk it). FK CASCADE removes derived
        rows exactly as :meth:`delete_song` does. Paths that match no row are skipped.
        """
        with map_persistence_exceptions(self._session):
            if not paths:
                return 0
            stmt = delete(_T).where(_T.c.library_id == library_id, _T.c.path.in_(paths)).returning(_T.c.id)
            with self._session.begin_nested():
                removed = len(self._session.execute(stmt).fetchall())
            self._session.commit()
            return removed

    # ── filtered queries ────────────────────────────────────────

    def get_songs_by_ids(self, song_ids: list[int]) -> list[SongRow]:
        """Fetch multiple songs by their primary keys."""
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return []
            stmt = select(_T).where(_T.c.id.in_(song_ids))
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def list_songs(self, library_id: int, *, limit: int | None = None, with_chromaprint: bool = True) -> list[SongRow]:
        """Return full song rows belonging to a library.

        ``with_chromaprint=False`` reads ``NULL`` in place of each fingerprint
        (~1.7 KB a song): for whole-library jobs that never use it.
        """
        with map_persistence_exceptions(self._session):
            columns = [
                column if with_chromaprint or column.name != "chromaprint" else null().label("chromaprint")
                for column in _T.c
            ]
            stmt = select(*columns).where(_T.c.library_id == library_id)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def list_assessed_sources(self, library_id: int) -> dict[str, str]:
        """``normalized_path -> conversion_source`` of a library's songs with a conversion record."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T.c.normalized_path, _T.c.conversion_source).where(
                _T.c.library_id == library_id, _T.c.conversion_source.is_not(None)
            )
            return {row[0]: row[1] for row in self._session.execute(stmt)}

    def list_song_stat_facts(self, library_id: int) -> dict[str, tuple[int, int]]:
        """``normalized_path -> (modified_time, file_size)`` for every song in a library, columns only."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T.c.normalized_path, _T.c.modified_time, _T.c.file_size).where(_T.c.library_id == library_id)
            return {r[0]: (r[1], r[2]) for r in self._session.execute(stmt)}

    def list_song_sizes(self, library_id: int) -> list[tuple[str, int, float | None]]:
        """``(normalized_path, file_size, duration_seconds)`` for every song in a library."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T.c.normalized_path, _T.c.file_size, _T.c.duration_seconds).where(
                _T.c.library_id == library_id
            )
            return [(r[0], r[1], r[2]) for r in self._session.execute(stmt)]

    def list_existing_song_paths(self, library_id: int, paths: list[str]) -> list[str]:
        """Return paths from *paths* that already exist in a library."""
        with map_persistence_exceptions(self._session):
            if not paths:
                return []
            stmt = select(_T.c.path).where(
                _T.c.library_id == library_id,
                _T.c.path.in_(paths),
            )
            result = self._session.execute(stmt)
            return [row[0] for row in result.all()]

    def get_song_ids_by_normalized_paths(self, identities: list[tuple[int, str]]) -> dict[tuple[int, str], int]:
        """Resolve ``(library_id, normalized_path)`` natural keys to song primary keys.

        Set-based: one ``library_id = ? AND normalized_path IN (...)`` query per
        library and chunk of paths (no per-song lookup loop), which uses
        uq_songs_library_norm_path. An OR of one pair per song does not: over the
        whole library (calibration apply) it hit the statement timeout.
        Returns ``{(library_id, normalized_path): song_id}``. This is the
        storage-side resolver the tag facade uses to translate domain
        ``SongIdentity`` values into internal song primary keys.
        """
        by_library: dict[int, list[str]] = {}
        for library_id, normalized_path in identities:
            by_library.setdefault(library_id, []).append(normalized_path)
        found: dict[tuple[int, str], int] = {}
        for library_id, paths in by_library.items():
            unique = list(dict.fromkeys(paths))
            for start in range(0, len(unique), SONG_RESOLVE_BATCH):
                stmt = select(_T.c.normalized_path, _T.c.id).where(
                    _T.c.library_id == library_id,
                    _T.c.normalized_path.in_(unique[start : start + SONG_RESOLVE_BATCH]),
                )
                with map_persistence_exceptions(self._session):
                    rows = self._session.execute(stmt).all()
                for path, song_id in rows:
                    found[(library_id, path)] = song_id
        return found

    def get_song_ids_by_paths(self, library_id: int, paths: list[str]) -> dict[str, int]:
        """Return song IDs keyed by path within a library."""
        with map_persistence_exceptions(self._session):
            if not paths:
                return {}
            stmt = select(_T.c.path, _T.c.id).where(
                _T.c.library_id == library_id,
                _T.c.path.in_(paths),
            )
            result = self._session.execute(stmt)
            return {row[0]: row[1] for row in result.all()}

    def find_song_by_chromaprint(self, library_id: int, chromaprint: str) -> SongRow | None:
        """Find a song by chromaprint within a library."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(
                _T.c.chromaprint == chromaprint,
                _T.c.library_id == library_id,
            )
            result = self._session.execute(stmt)
            row = result.fetchone()
            return _row_to_dto(row) if row else None

    def list_songs_by_chromaprint(self, library_id: int, chromaprint: str, *, limit: int) -> ChromaprintSongRows:
        """Return a bounded chromaprint window and whether it is complete.

        The query fetches one sentinel row beyond the nominal bound. It never
        materializes an unbounded match set; ``complete`` is false when the
        sentinel exists. Results are deterministically ordered by ``id``.
        """
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_T)
                .where(
                    _T.c.chromaprint == chromaprint,
                    _T.c.library_id == library_id,
                )
                .order_by(_T.c.id)
                .limit(limit + 1)
            )
            result = self._session.execute(stmt)
            rows = [_row_to_dto(r) for r in result.all()]
            return ChromaprintSongRows(songs=rows[:limit], complete=len(rows) <= limit)

    def list_songs_for_folder(self, library_id: int, folder_rel_path: str) -> list[SongRow]:
        """Return songs whose relative path is beneath the requested folder.

        For a non-root folder this is prefix-RECURSIVE: it returns the whole
        descendant subtree, not just direct members. At the library root
        (``""`` or ``"."``) only root-level direct members are returned, since
        there is no parent folder to recurse beneath. For direct members of
        exactly one folder use :meth:`list_songs_in_exact_folder`.
        """
        with map_persistence_exceptions(self._session):
            if folder_rel_path in ("", "."):
                stmt = select(_T).where(
                    _T.c.library_id == library_id,
                    ~_T.c.normalized_path.like("%/%"),
                )
                result = self._session.execute(stmt)
                return [_row_to_dto(r) for r in result.all()]

            prefix = folder_rel_path.rstrip("/") + "/"
            escaped_prefix = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = select(_T).where(
                _T.c.library_id == library_id,
                _T.c.normalized_path.like(escaped_prefix + "%", escape="\\"),
            )
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def list_songs_in_exact_folder(self, library_id: int, folder_rel_path: str) -> list[SongRow]:
        """Return songs that are DIRECT members of exactly one folder.

        A direct member's ``normalized_path`` has the folder as its parent
        (``<folder>/<name>``) with no deeper segment. The anchored prefix
        ``LIKE`` is an index range on ``ix_songs_library_norm_path_prefix``; nested
        descendants are excluded by the negative wildcard predicate. Use
        :meth:`list_songs_for_folder` for the recursive whole-subtree read.
        """
        with map_persistence_exceptions(self._session):
            if folder_rel_path in ("", "."):
                stmt = select(_T).where(
                    _T.c.library_id == library_id,
                    ~_T.c.normalized_path.like("%/%"),
                )
                result = self._session.execute(stmt)
                return [_row_to_dto(r) for r in result.all()]

            prefix = folder_rel_path.rstrip("/") + "/"
            escaped_prefix = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = select(_T).where(
                _T.c.library_id == library_id,
                _T.c.normalized_path.like(escaped_prefix + "%", escape="\\"),
                ~_T.c.normalized_path.like(escaped_prefix + "%/%", escape="\\"),
            )
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def list_songs_after_normalized_path(
        self,
        library_id: int,
        *,
        after_normalized_path: str | None,
        limit: int,
    ) -> list[SongRow]:
        """Return one bounded ordered page of a library's songs for a maintenance sweep.

        Rows are ordered by ``normalized_path`` and the page starts strictly after
        *after_normalized_path* (exclusive), so a caller can walk the whole library
        one bounded page at a time using the last row's ``normalized_path`` as the
        next cursor. ``(library_id, normalized_path)`` is unique, so the order is
        total and no page boundary can skip or repeat a row. This is a
        maintenance-only bounded read: it materializes at most *limit* rows and
        never the whole library.
        """
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(_T.c.library_id == library_id)
            if after_normalized_path is not None:
                stmt = stmt.where(_T.c.normalized_path > after_normalized_path)
            stmt = stmt.order_by(_T.c.normalized_path).limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    # ── mutation / maintenance ──────────────────────────────────

    def list_orphaned_song_ids(self) -> list[int]:
        """Return song ids whose ``library_id`` has no matching library."""
        with map_persistence_exceptions(self._session):
            from nomarr.persistence.models.library import Library

            lib_table = Library.__table__
            stmt = (
                select(_T.c.id).outerjoin(lib_table, _T.c.library_id == lib_table.c.id).where(lib_table.c.id.is_(None))
            )
            result = self._session.execute(stmt)
            return [row[0] for row in result.all()]

    def truncate_songs(self) -> None:
        """Delete all rows from ``songs``."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_T))
            self._session.commit()

    def truncate_song_links(self) -> None:
        """Delete all rows from the ``song_tags`` junction table."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(cast("Table", SongTag.__table__)))
            self._session.commit()

    def count_songs(self, library_id: int) -> int:
        """Return the number of songs belonging to *library_id*."""
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_T).where(_T.c.library_id == library_id)
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def song_totals(self, library_id: int | None = None) -> tuple[int, float, int]:
        """``(songs, total duration seconds, total bytes)``, for one library or all of them."""
        stmt = select(
            func.count(),
            func.coalesce(func.sum(_T.c.duration_seconds), 0),
            func.coalesce(func.sum(_T.c.file_size), 0),
        ).select_from(_T)
        if library_id is not None:
            stmt = stmt.where(_T.c.library_id == library_id)
        with map_persistence_exceptions(self._session):
            count, duration, size = self._session.execute(stmt).one()
        return int(count), float(duration), int(size)

    def count_recently_tagged(self, cutoff_ms: int) -> int:
        """Count songs with ``last_tagged_at >= cutoff_ms``."""
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_T).where(_T.c.last_tagged_at >= cutoff_ms)
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def list_tracks_for_matching(
        self,
        library_id: int,
        *,
        limit: int | None = None,
    ) -> list[SongRow]:
        """Return song rows for a library ordered by id (for fuzzy matching)."""
        with map_persistence_exceptions(self._session):
            stmt = select(_T).where(_T.c.library_id == library_id).order_by(_T.c.id)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def search_song_page(
        self,
        *,
        text_pattern: str | None,
        artist_pattern: str | None,
        album_pattern: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[int], int]:
        """One page of song ids matching ILIKE filters, ordered by artist, album, title.

        Patterns use ``\\`` as the escape character, so callers escape ``%``, ``_`` and
        ``\\`` in literal text.

        Filters match any value of the ``default``-namespace tag. ``text_pattern``
        matches title, artist or album, or only title when an artist or album
        filter is also given. Sorting is case-insensitive with missing values
        last. Returns ``(page_ids, total_matches)``.
        """

        # One grouped pass over the artist, album and title tags gives every song its sort
        # keys and match flags. Per-song subqueries for the keys ran 3 x 46k lookups before
        # the LIMIT: 6.8 s to browse, 3.3 s for "the" (measured 2026-12-20); this is 0.3 s.
        tag = _TAGS.c
        lowered = func.lower(tag.value)

        def hit(name: str, pattern: str) -> Any:
            return func.bool_or(and_(tag.name == name, tag.value.ilike(pattern, escape="\\")))

        columns: list[Any] = [
            _SONG_TAGS.c.song_id.label("song_id"),
            func.min(lowered).filter(tag.name == "artist").label("artist"),
            func.min(lowered).filter(tag.name == "album").label("album"),
            func.min(lowered).filter(tag.name == "title").label("title"),
        ]
        conditions: list[str] = []
        if artist_pattern:
            columns.append(hit("artist", artist_pattern).label("artist_hit"))
            conditions.append("artist_hit")
        if album_pattern:
            columns.append(hit("album", album_pattern).label("album_hit"))
            conditions.append("album_hit")
        if text_pattern:
            columns.append(hit("title", text_pattern).label("title_hit"))
            if artist_pattern or album_pattern:
                conditions.append("title_hit")
            else:
                columns.append(hit("artist", text_pattern).label("text_artist_hit"))
                columns.append(hit("album", text_pattern).label("text_album_hit"))
                conditions.append("text_hit")
        keys = (
            select(*columns)
            .select_from(_SONG_TAGS.join(_TAGS, tag.id == _SONG_TAGS.c.tag_id))
            .where(tag.namespace == "default", tag.name.in_(("artist", "album", "title")))
            .group_by(_SONG_TAGS.c.song_id)
            .cte("song_keys")
        )
        k = keys.c

        def flag(name: str) -> Any:
            if name == "text_hit":
                return or_(k.title_hit.is_(True), k.text_artist_hit.is_(True), k.text_album_hit.is_(True))
            return keys.c[name].is_(True)

        where = [flag(name) for name in conditions]
        joined = _T.outerjoin(keys, k.song_id == _T.c.id)
        with map_persistence_exceptions(self._session):
            # The total rides on the page rows (window count before LIMIT), so the grouped
            # pass runs once; only a page past the end needs its own count.
            stmt = (
                select(_T.c.id, func.count().over().label("total"))
                .select_from(joined)
                .where(*where)
                .order_by(k.artist.asc().nulls_last(), k.album.asc().nulls_last(), k.title.asc().nulls_last(), _T.c.id)
                .limit(limit)
                .offset(offset)
            )
            rows = self._session.execute(stmt).all()
            if rows:
                return [row[0] for row in rows], int(rows[0][1])
            count = select(func.count()).select_from(joined if where else _T).where(*where)
            return [], int(self._session.execute(count).scalar() or 0)
