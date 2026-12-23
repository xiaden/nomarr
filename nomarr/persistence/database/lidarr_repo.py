"""LidarrRepository — the folder notices and re-acquire requests of the optional Lidarr connection.

Two small tables, nothing joined to library rows except one prune: a notice is a folder
Lidarr has yet to rescan; a request is a song (by library uuid and library-relative path)
whose album was sent to Lidarr.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, delete, exists, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.lidarr_limits import LIDARR_NOTICE_MAX_DOUBLINGS
from nomarr.persistence.models.library import Library as LibraryModel
from nomarr.persistence.models.lidarr_notice import LidarrNotice as LidarrNoticeModel
from nomarr.persistence.models.lidarr_request import LidarrRequest as LidarrRequestModel
from nomarr.persistence.models.song import Song as SongModel
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.engine import Result
    from sqlalchemy.orm import Session, scoped_session

_NOTICES = cast("Table", LidarrNoticeModel.__table__)
_REQUESTS = cast("Table", LidarrRequestModel.__table__)
_SONGS = cast("Table", SongModel.__table__)
_LIBRARIES = cast("Table", LibraryModel.__table__)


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

    def list_requests(self) -> list[dict[str, Any]]:
        """Every stored request."""
        with map_persistence_exceptions(self._session):
            return [dict(r._mapping) for r in self._session.execute(select(_REQUESTS))]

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

    def fail_interrupted(self, detail: str) -> int:
        """Requests left ``searching`` by a restart become ``failed``; returns how many."""
        stmt = update(_REQUESTS).where(_REQUESTS.c.outcome == "searching").values(outcome="failed", detail=detail)
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(stmt)
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]

    def prune_requests(self) -> int:
        """Drop requests of songs that are no longer flagged for re-acquiring (replaced, rescanned or dismissed)."""
        still_flagged = exists(
            select(1)
            .select_from(_SONGS.join(_LIBRARIES, _LIBRARIES.c.id == _SONGS.c.library_id))
            .where(
                _LIBRARIES.c.library_uuid == _REQUESTS.c.library_uuid,
                _SONGS.c.normalized_path == _REQUESTS.c.normalized_path,
                _SONGS.c.reacquire_reason.is_not(None),
            )
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                result = self._session.execute(
                    delete(_REQUESTS).where(~still_flagged, _REQUESTS.c.outcome != "searching")
                )
            self._session.commit()
            return int(result.rowcount)  # type: ignore[attr-defined]
