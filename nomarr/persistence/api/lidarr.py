"""Lidarr-connection persistence sub-facade (``LidarrDb``): folder notices and re-acquire requests."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.helpers.constants.lidarr_limits import REQUEST_ARRIVED, REQUESTS_DELIVERED
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted, LidarrRequestRecord, LidarrTurn
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.persistence.database.lidarr_repo import LidarrRepository


def _record(row: dict[str, Any]) -> LidarrRequestRecord:
    return LidarrRequestRecord(
        library_uuid=str(row["library_uuid"]),
        normalized_path=str(row["normalized_path"]),
        album_id=row["album_id"],
        outcome=str(row["outcome"]),
        detail=row["detail"],
        requested_at=int(row["requested_at"]),
    )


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

    def list_requests(self, outcomes: Sequence[str]) -> list[LidarrRequestRecord]:
        """Every request with one of *outcomes*, by path."""
        return [_record(r) for r in self._repo.list_requests(outcomes)]

    def recent_requests(self, limit: int) -> list[LidarrRequestRecord]:
        """The *limit* requests changed last, latest first, without those still in line."""
        return [_record(r) for r in self._repo.recent_requests(limit)]

    def count_requests(self) -> dict[str, tuple[int, int]]:
        """Per outcome, how many songs and how many album folders have it."""
        return self._repo.count_requests()

    def song_request_arrived(self, library_uuid: str, normalized_path: str) -> bool:
        """Whether Lidarr's download for this very song arrived (its file was replaced)."""
        return self._repo.has_request(library_uuid, normalized_path, (REQUEST_ARRIVED,))

    def folder_request_delivered(self, library_uuid: str, normalized_path: str) -> bool:
        """Whether an album download for the folder of this song was grabbed, arrived or was taken in."""
        return self._repo.has_request_in_folder(library_uuid, normalized_path, REQUESTS_DELIVERED)

    def album_request(self, album_id: int, outcomes: Sequence[str]) -> LidarrRequestRecord | None:
        """A request already made for this Lidarr album with one of *outcomes*."""
        r = self._repo.album_request(album_id, outcomes)
        return _record(r) if r is not None else None

    # The line -------------------------------------------------------------

    def line_up_flagged(self, reason: str, search: str) -> LidarrAccepted:
        """Put every song flagged for *reason* matching *search* in line, with the other flagged songs of their albums.

        A song sent with success, or already in line, is left as it is.
        """
        return self._repo.line_up_flagged(reason, search, now=now_ms().value)

    def line_up_albums(self, albums: Sequence[tuple[str, str]]) -> LidarrAccepted:
        """Put the flagged songs in the folders of the given songs (``(library_uuid, normalized_path)``) first in line.

        A song already grabbed, queued or being worked on keeps that outcome.
        """
        return self._repo.line_up_albums(albums, now=now_ms().value)

    def next_in_line(self) -> LidarrTurn | None:
        """The album folder whose turn it is."""
        r = self._repo.next_in_line()
        return LidarrTurn(str(r["library_uuid"]), str(r["folder"]), str(r["outcome"])) if r is not None else None

    def take_folder(self, turn: LidarrTurn) -> list[str]:
        """Mark the folder's waiting songs as being worked on; returns their library-relative paths."""
        return self._repo.take_folder(turn.library_uuid, turn.folder, now=now_ms().value)

    def clear_line(self) -> int:
        """Forget the requests still waiting; what was already sent keeps its outcome."""
        return self._repo.clear_line()

    def resume_interrupted_requests(self) -> int:
        """Put requests a restart left half done back in line."""
        return self._repo.resume_interrupted()

    def prune_requests(self) -> int:
        """Forget requests of songs no longer flagged for re-acquiring, keeping sent ones until their folder is measured."""
        return self._repo.prune_requests()
