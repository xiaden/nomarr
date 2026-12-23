"""Lidarr-connection persistence sub-facade (``LidarrDb``): folder notices and re-acquire requests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.persistence.database.lidarr_repo import LidarrRepository


class LidarrDb:
    """Intent surface for the optional Lidarr connection, wired as ``db.lidarr``."""

    def __init__(self, lidarr_repo: LidarrRepository) -> None:
        self._repo = lidarr_repo

    # Folder notices -----------------------------------------------------

    def queue_folders(self, folders: Sequence[str], *, max_queued: int) -> int:
        """Remember folders to report to Lidarr; one already waiting is not added twice."""
        return self._repo.add_notices(folders, now=now_ms().value, max_queued=max_queued)

    def due_folders(self, limit: int) -> list[str]:
        """Queued folders whose next try has come."""
        return self._repo.due_notices(now_ms().value, limit)

    def count_queued_folders(self) -> int:
        return self._repo.count_notices()

    def last_folder_error(self) -> str | None:
        return self._repo.last_notice_error()

    def folders_reported(self, folders: Sequence[str], *, read_at: int) -> None:
        """Lidarr accepted these folders, read from the queue at *read_at*: take them off unless queued again since."""
        self._repo.delete_notices(folders, queued_before=read_at)

    def folders_failed(self, folders: Sequence[str], error: str, *, retry_s: int, retry_max_s: int) -> None:
        """Lidarr did not take these folders: keep them, try again later."""
        self._repo.fail_notices(folders, error, now=now_ms().value, retry_s=retry_s, retry_max_s=retry_max_s)

    # Re-acquire requests ------------------------------------------------

    def save_requests(self, records: Sequence[LidarrRequestRecord], *, keep: Sequence[str] = ()) -> None:
        """Store (or replace) what became of each song's request; a stored outcome in *keep* is left as it is."""
        now = now_ms().value
        self._repo.upsert_requests(
            [
                {
                    "library_uuid": r.library_uuid,
                    "normalized_path": r.normalized_path,
                    "album_id": r.album_id,
                    "outcome": r.outcome,
                    "detail": r.detail,
                    "requested_at": now,
                }
                for r in records
            ],
            keep_outcomes=keep,
        )

    def list_requests(self) -> list[LidarrRequestRecord]:
        return [
            LidarrRequestRecord(
                library_uuid=str(r["library_uuid"]),
                normalized_path=str(r["normalized_path"]),
                album_id=r["album_id"],
                outcome=str(r["outcome"]),
                detail=r["detail"],
                requested_at=int(r["requested_at"]),
            )
            for r in self._repo.list_requests()
        ]

    def album_request(self, album_id: int, outcomes: Sequence[str]) -> LidarrRequestRecord | None:
        """A request already made for this Lidarr album with one of *outcomes*."""
        r = self._repo.album_request(album_id, outcomes)
        if r is None:
            return None
        return LidarrRequestRecord(
            library_uuid=str(r["library_uuid"]),
            normalized_path=str(r["normalized_path"]),
            album_id=r["album_id"],
            outcome=str(r["outcome"]),
            detail=r["detail"],
            requested_at=int(r["requested_at"]),
        )

    def fail_interrupted_requests(self, detail: str) -> int:
        return self._repo.fail_interrupted(detail)

    def prune_requests(self) -> int:
        """Forget requests of songs no longer flagged for re-acquiring."""
        return self._repo.prune_requests()
