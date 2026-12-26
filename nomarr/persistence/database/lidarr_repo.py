"""LidarrRepository — the folder notices and re-acquire requests of the optional Lidarr connection.

Two small tables, nothing joined to library rows except one prune: a notice is a folder
Lidarr has yet to rescan; a request is a song (by library uuid and library-relative path)
whose album was sent to Lidarr.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import (
    Table,
    and_,
    case,
    delete,
    exists,
    func,
    literal,
    literal_column,
    null,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_NOTICE_MAX_DOUBLINGS,
    REQUEST_ARRIVED,
    REQUEST_ARTIST_ADDED,
    REQUEST_GRABBED,
    REQUEST_IN_LINE,
    REQUEST_MATCHED,
    REQUEST_NEXT,
    REQUEST_SEARCHING,
    REQUEST_TAKEN_IN,
    REQUESTS_KEPT_WHEN_SENT,
    REQUESTS_SENDABLE,
    REQUESTS_WAITING,
)
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted
from nomarr.persistence.models.library import Library as LibraryModel
from nomarr.persistence.models.lidarr_notice import LidarrNotice as LidarrNoticeModel
from nomarr.persistence.models.lidarr_request import LidarrRequest as LidarrRequestModel
from nomarr.persistence.models.song import Song as SongModel
from nomarr.persistence.sql.album_folder import folder_of
from nomarr.persistence.sql.exceptions import map_persistence_exceptions
from nomarr.persistence.sql.flagged_songs import flagged_songs

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy import ColumnElement
    from sqlalchemy.engine import Result
    from sqlalchemy.orm import Session, scoped_session

_NOTICES = cast("Table", LidarrNoticeModel.__table__)
_REQUESTS = cast("Table", LidarrRequestModel.__table__)
_SONGS = cast("Table", SongModel.__table__)
_LIBRARIES = cast("Table", LibraryModel.__table__)

#: The folder a requested song lies in: an album, and what the line takes at a time.
_FOLDER = folder_of(_REQUESTS.c.normalized_path)


class LidarrRepository:
    """Repository for ``lidarr_notices`` and ``lidarr_requests``."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    # ── notices ──────────────────────────────────────────────────

    def add_notices(self, folders: Sequence[str], *, now: int, max_queued: int) -> int:
        """Queue *folders*. Returns how many were not queued before.

        A folder already queued keeps its place and retry state but takes the new ``queued_at``,
        so a send already reading it does not take it off the queue (see ``delete_notices``).
        Nothing is added once *max_queued* folders wait.
        """
        if not folders:
            return 0
        with map_persistence_exceptions(self._session):
            queued = int(self._session.execute(select(func.count()).select_from(_NOTICES)).scalar_one())
            room = max(0, max_queued - queued)
            fresh = sorted(set(folders))[:room]
            if not fresh:
                self._session.rollback()
                return 0
            insert = pg_insert(_NOTICES).values(
                [{"folder": f, "queued_at": now, "attempts": 0, "next_try_at": now} for f in fresh]
            )
            upsert = insert.on_conflict_do_update(
                index_elements=["folder"], set_={"queued_at": insert.excluded.queued_at}
            )
            with self._session.begin_nested():
                # xmax = 0 is true for a row inserted, false for one updated.
                result: Result[Any] = self._session.execute(upsert.returning(literal_column("(xmax = 0)")))
                inserted = [bool(r[0]) for r in result]
            self._session.commit()
            return sum(inserted)

    def due_notices(self, now: int, limit: int) -> list[str]:
        """Folders whose next try is due, oldest first."""
        stmt = (
            select(_NOTICES.c.folder)
            .where(_NOTICES.c.next_try_at <= now)
            .order_by(_NOTICES.c.queued_at, _NOTICES.c.folder)
            .limit(limit)
        )
        with map_persistence_exceptions(self._session):
            return [str(r[0]) for r in self._session.execute(stmt)]

    def count_notices(self) -> int:
        """Folders still waiting to be reported."""
        with map_persistence_exceptions(self._session):
            return int(self._session.execute(select(func.count()).select_from(_NOTICES)).scalar_one())

    def last_notice_error(self) -> str | None:
        """The error of the most recently failed notice, ``None`` when none has failed."""
        stmt = (
            select(_NOTICES.c.last_error)
            .where(_NOTICES.c.last_error.is_not(None))
            .order_by(_NOTICES.c.next_try_at.desc())
            .limit(1)
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).first()
            return str(row[0]) if row is not None else None

    def delete_notices(self, folders: Sequence[str], *, queued_before: int) -> None:
        """Drop reported folders queued before *queued_before*; one queued again since stays for the next send."""
        if not folders:
            return
        stmt = delete(_NOTICES).where(_NOTICES.c.folder.in_(list(folders)), _NOTICES.c.queued_at < queued_before)
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(stmt)
            self._session.commit()

    def fail_notices(self, folders: Sequence[str], error: str, *, now: int, retry_s: int, retry_max_s: int) -> None:
        """Keep *folders* queued: count the attempt, doubling the wait before the next one up to *retry_max_s*."""
        if not folders:
            return
        doublings = func.least(_NOTICES.c.attempts, LIDARR_NOTICE_MAX_DOUBLINGS)
        wait_ms = func.least(retry_max_s, retry_s * func.power(2, doublings)) * 1000
        stmt = (
            update(_NOTICES)
            .where(_NOTICES.c.folder.in_(list(folders)))
            .values(
                attempts=_NOTICES.c.attempts + 1,
                next_try_at=now + wait_ms,
                last_error=error,
            )
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(stmt)
            self._session.commit()

    # ── requests ─────────────────────────────────────────────────

    def upsert_requests(self, rows: Sequence[dict[str, Any]], *, keep_outcomes: Sequence[str] = ()) -> None:
        """Store each song's request (``library_uuid``, ``normalized_path``, ``album_id``, ``outcome``, ``detail``, ``requested_at``)."""
        if not rows:
            return
        stmt = pg_insert(_REQUESTS).values(list(rows))
        stmt = stmt.on_conflict_do_update(
            index_elements=["library_uuid", "normalized_path"],
            set_={c: stmt.excluded[c] for c in ("album_id", "outcome", "detail", "requested_at")},
            where=_REQUESTS.c.outcome.not_in(list(keep_outcomes)) if keep_outcomes else None,
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(stmt)
            self._session.commit()

    def list_requests(self, outcomes: Sequence[str]) -> list[dict[str, Any]]:
        """Every request with one of *outcomes*, by path."""
        stmt = select(_REQUESTS).where(_REQUESTS.c.outcome.in_(list(outcomes))).order_by(_REQUESTS.c.normalized_path)
        with map_persistence_exceptions(self._session):
            return [dict(r._mapping) for r in self._session.execute(stmt)]

    def recent_requests(self, limit: int) -> list[dict[str, Any]]:
        """The *limit* requests changed last, latest first, without those still in line."""
        stmt = (
            select(_REQUESTS)
            .where(_REQUESTS.c.outcome.not_in((*REQUESTS_WAITING, REQUEST_TAKEN_IN)))
            .order_by(_REQUESTS.c.requested_at.desc(), _REQUESTS.c.normalized_path)
            .limit(limit)
        )
        with map_persistence_exceptions(self._session):
            return [dict(r._mapping) for r in self._session.execute(stmt)]

    def count_requests(self) -> dict[str, tuple[int, int]]:
        """Per outcome, how many songs and how many folders have it (requests kept only as evidence are left out)."""
        folders = func.count(func.distinct(_REQUESTS.c.library_uuid + "/" + _FOLDER))
        stmt = (
            select(_REQUESTS.c.outcome, func.count(), folders)
            .where(_REQUESTS.c.outcome != REQUEST_TAKEN_IN)
            .group_by(_REQUESTS.c.outcome)
        )
        with map_persistence_exceptions(self._session):
            return {str(r[0]): (int(r[1]), int(r[2])) for r in self._session.execute(stmt)}

    def line_up_flagged(self, reason: str, search: str, *, now: int) -> LidarrAccepted:
        """Put every flagged song of *reason* matching *search* in line, and the other flagged songs of their albums.

        An album is worked off whole, so a song of another reason lying in one of those folders goes in
        line with it. A song already in line, being worked on or sent with success is left as it is.
        """
        album_song = _SONGS.alias("album_song")
        matching = select(_SONGS.c.library_id, folder_of(_SONGS.c.normalized_path)).where(
            *flagged_songs(reason, search)
        )
        songs = (
            select(
                _LIBRARIES.c.library_uuid,
                album_song.c.normalized_path,
                null(),
                literal(REQUEST_IN_LINE),
                null(),
                literal(now),
            )
            .select_from(album_song.join(_LIBRARIES, _LIBRARIES.c.id == album_song.c.library_id))
            .where(
                album_song.c.reacquire_reason.is_not(None),
                tuple_(album_song.c.library_id, folder_of(album_song.c.normalized_path)).in_(matching),
            )
        )
        return self._line_up(songs, replace_when=_REQUESTS.c.outcome.in_(REQUESTS_SENDABLE))

    def line_up_albums(self, albums: Sequence[tuple[str, str]], *, now: int) -> LidarrAccepted:
        """Put every flagged song in the folders of the given songs in line, before the rest of it.

        *albums* are ``(library_uuid, normalized_path)`` of one song each; the song itself need not be
        flagged. A song already grabbed, queued or being worked on keeps its outcome.
        """
        if not albums:
            return LidarrAccepted(0, 0)
        wanted = or_(
            *(
                and_(_LIBRARIES.c.library_uuid == uuid, folder_of(_SONGS.c.normalized_path) == folder_of(literal(path)))
                for uuid, path in albums
            )
        )
        songs = (
            select(
                _LIBRARIES.c.library_uuid,
                _SONGS.c.normalized_path,
                null(),
                literal(REQUEST_NEXT),
                null(),
                literal(now),
            )
            .select_from(_SONGS.join(_LIBRARIES, _LIBRARIES.c.id == _SONGS.c.library_id))
            .where(_SONGS.c.reacquire_reason.is_not(None), wanted)
        )
        return self._line_up(songs, replace_when=_REQUESTS.c.outcome.not_in(REQUESTS_KEPT_WHEN_SENT))

    def _line_up(self, songs: Any, *, replace_when: ColumnElement[bool]) -> LidarrAccepted:
        """Store a request for each selected song, replacing one it already has only when *replace_when*."""
        insert = pg_insert(_REQUESTS).from_select(
            ["library_uuid", "normalized_path", "album_id", "outcome", "detail", "requested_at"], songs
        )
        stmt = insert.on_conflict_do_update(
            index_elements=["library_uuid", "normalized_path"],
            set_={c: insert.excluded[c] for c in ("album_id", "outcome", "detail", "requested_at")},
            where=replace_when,
        ).returning(_REQUESTS.c.library_uuid, _FOLDER)
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                stored = [(str(r[0]), str(r[1])) for r in self._session.execute(stmt)]
            self._session.commit()
        return LidarrAccepted(albums=len(set(stored)), songs=len(stored))

    def next_in_line(self) -> dict[str, Any] | None:
        """The request whose turn it is, with its ``folder``; ``None`` when nothing waits."""
        turn = case({outcome: n for n, outcome in enumerate(REQUESTS_WAITING)}, value=_REQUESTS.c.outcome)
        stmt = (
            select(_REQUESTS.c.library_uuid, _REQUESTS.c.outcome, _FOLDER.label("folder"))
            .where(_REQUESTS.c.outcome.in_(REQUESTS_WAITING))
            .order_by(turn, _REQUESTS.c.requested_at, _REQUESTS.c.normalized_path)
            .limit(1)
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).first()
            return dict(row._mapping) if row is not None else None

    def take_folder(self, library_uuid: str, folder: str, *, now: int) -> list[str]:
        """Mark the songs waiting in one folder as being worked on; returns their paths."""
        stmt = (
            update(_REQUESTS)
            .where(
                _REQUESTS.c.library_uuid == library_uuid,
                _FOLDER.in_([folder]),
                _REQUESTS.c.outcome.in_(REQUESTS_WAITING),
            )
            .values(outcome=REQUEST_SEARCHING, detail=None, requested_at=now)
            .returning(_REQUESTS.c.normalized_path)
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                paths = sorted(str(r[0]) for r in self._session.execute(stmt))
            self._session.commit()
            return paths

    def clear_line(self) -> int:
        """Forget every request still waiting, for its turn or for Lidarr to scan a new artist; returns how many."""
        return self._change(
            delete(_REQUESTS).where(_REQUESTS.c.outcome.in_((*REQUESTS_WAITING, REQUEST_ARTIST_ADDED, REQUEST_MATCHED)))
        )

    def _change(self, stmt: Any) -> int:
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(stmt)
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]

    def album_request(self, album_id: int, outcomes: Sequence[str]) -> dict[str, Any] | None:
        """The latest request for a Lidarr album with one of *outcomes*, ``None`` when there is none."""
        stmt = (
            select(_REQUESTS)
            .where(_REQUESTS.c.album_id == album_id, _REQUESTS.c.outcome.in_(list(outcomes)))
            .order_by(_REQUESTS.c.requested_at.desc())
            .limit(1)
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).first()
            return dict(row._mapping) if row is not None else None

    def resume_interrupted(self) -> int:
        """Requests a restart left half done go back to the front of the line; returns how many."""
        return self._change(
            update(_REQUESTS).where(_REQUESTS.c.outcome == REQUEST_SEARCHING).values(outcome=REQUEST_NEXT)
        )

    def has_request_in_folder(self, library_uuid: str, normalized_path: str, outcomes: Sequence[str]) -> bool:
        """Whether a song in the folder of *normalized_path* has a request with one of *outcomes*."""
        stmt = select(
            exists().where(
                _REQUESTS.c.library_uuid == library_uuid,
                folder_of(literal(normalized_path)) == _FOLDER,
                _REQUESTS.c.outcome.in_(list(outcomes)),
            )
        )
        with map_persistence_exceptions(self._session):
            return bool(self._session.execute(stmt).scalar_one())

    def has_request(self, library_uuid: str, normalized_path: str, outcomes: Sequence[str]) -> bool:
        """Whether this song has a request with one of *outcomes*."""
        stmt = select(
            exists().where(
                _REQUESTS.c.library_uuid == library_uuid,
                _REQUESTS.c.normalized_path == normalized_path,
                _REQUESTS.c.outcome.in_(list(outcomes)),
            )
        )
        with map_persistence_exceptions(self._session):
            return bool(self._session.execute(stmt).scalar_one())

    def prune_requests(self) -> int:
        """Forget requests of songs that are no longer flagged for re-acquiring (replaced, rescanned or dismissed).

        A request whose album was sent with success is not forgotten at once: the song's new file has not been
        measured yet, and the request is what tells that measurement the lossless copy came from Lidarr. It
        stays as ``taken_in`` until every song in its folder has a source record, and is then dropped.
        """
        still_flagged = exists(
            select(1)
            .select_from(_SONGS.join(_LIBRARIES, _LIBRARIES.c.id == _SONGS.c.library_id))
            .where(
                _LIBRARIES.c.library_uuid == _REQUESTS.c.library_uuid,
                _SONGS.c.normalized_path == _REQUESTS.c.normalized_path,
                _SONGS.c.reacquire_reason.is_not(None),
            )
        )
        folder_unrecorded = exists(
            select(1)
            .select_from(_SONGS.join(_LIBRARIES, _LIBRARIES.c.id == _SONGS.c.library_id))
            .where(
                _LIBRARIES.c.library_uuid == _REQUESTS.c.library_uuid,
                _SONGS.c.conversion_source.is_(None),
                folder_of(_SONGS.c.normalized_path) == _FOLDER,
            )
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(
                    update(_REQUESTS)
                    .where(~still_flagged, _REQUESTS.c.outcome.in_((REQUEST_GRABBED, REQUEST_ARRIVED)))
                    .values(outcome=REQUEST_TAKEN_IN)
                )
                dropped = self._session.execute(
                    delete(_REQUESTS).where(
                        or_(
                            and_(
                                ~still_flagged,
                                _REQUESTS.c.outcome.not_in((REQUEST_SEARCHING, REQUEST_TAKEN_IN)),
                            ),
                            and_(_REQUESTS.c.outcome == REQUEST_TAKEN_IN, ~folder_unrecorded),
                        )
                    )
                )
            self._session.commit()
            return int(dropped.rowcount)  # type: ignore[attr-defined]
