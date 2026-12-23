"""The optional Lidarr connection (Settings card, Curate's re-acquire button).

Off by default. With it on, conversions tell Lidarr about the files they change and songs
on Curate's re-acquire list can be sent to Lidarr for a better copy. The key is a sealed
setting: nothing here returns it, and errors never carry it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.lidarr.lidarr_client_comp import LidarrError
from nomarr.helpers.constants.lidarr_limits import LIDARR_REACQUIRE_MAX_SONGS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord, LidarrSong, LidarrStatus, LidarrTestResult
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.lidarr_svc import LidarrService


class LidarrFacade:
    """Status, connection test, and re-acquire requests for the Lidarr connection."""

    def __init__(self, db: Database, service: LidarrService) -> None:
        self._db = db
        self._service = service

    def status(self) -> LidarrStatus:
        """Whether the connection is on and complete, and how many changed folders wait to be reported."""
        try:
            settings = self._service.settings()
            enabled, configured = settings.enabled, settings.usable
        except ValueError:  # an unreadable path mapping: on, but not usable
            enabled, configured = True, False
        queued = self._db.lidarr.count_queued_folders() if enabled else 0
        error = (self._service.last_error or self._db.lidarr.last_folder_error()) if enabled else None
        return LidarrStatus(enabled=enabled, configured=configured, queued_folders=queued, last_error=error)

    def test(self) -> LidarrTestResult:
        """Ask Lidarr who it is with the saved address and key; never raises."""
        try:
            client, settings = self._service.client()
        except (LidarrError, ValueError) as exc:
            return LidarrTestResult(ok=False, message=str(exc))
        try:
            version = str(client.system_status().get("version", ""))
            roots = tuple(str(r["path"]) for r in client.root_folders())
        except LidarrError as exc:
            return LidarrTestResult(ok=False, message=str(exc))
        finally:
            client.close()
        if not roots:
            return LidarrTestResult(ok=False, message="Lidarr answered but has no root folder", version=version)
        note = "Connected" if not settings.path_map else "Connected; path mapping is set"
        return LidarrTestResult(ok=True, message=f"{note} to Lidarr {version}", version=version, root_folders=roots)

    def reacquire(self, song_ids: list[str], *, force: bool = False) -> int:
        """Send songs to Lidarr to be fetched again; returns how many were accepted.

        Songs that are not on the re-acquire list (unknown, or already dismissed) are left out.

        Raises:
            ValueError: The connection is off or incomplete, a token is malformed, or too many songs were named.

        """
        if not self._service.settings().usable:
            msg = "The Lidarr connection is off or incomplete"
            raise ValueError(msg)
        if len(song_ids) > LIDARR_REACQUIRE_MAX_SONGS:
            msg = f"At most {LIDARR_REACQUIRE_MAX_SONGS} songs can be sent at once"
            raise ValueError(msg)
        songs: list[LidarrSong] = []
        for token in dict.fromkeys(song_ids):
            payload = decode_song_locator(token)
            library = self._db.library.get_library_by_uuid(payload.library_uuid)
            if library is None:
                msg = f"Unknown library for song locator: {payload.library_uuid}"
                raise ValueError(msg)
            identity = SongIdentity(
                library=LibraryIdentity(
                    library_uuid=payload.library_uuid, name=library.name, root_path=library.root_path
                ),
                normalized_path=payload.path,
            )
            record = self._db.library.get_conversion(identity)
            song = self._db.library.get_song(identity)
            if song is None or record is None or record[1] is None:
                continue
            songs.append(LidarrSong(payload.library_uuid, song.normalized_path, song.path))
        return self._service.submit(songs, force=force)

    def requests(self) -> list[tuple[str, LidarrRequestRecord]]:
        """What became of each song sent to Lidarr, as ``(song token, record)``; forgets songs no longer flagged."""
        self._db.lidarr.prune_requests()
        return [
            (encode_song_locator(SongIdentity(LibraryIdentity(r.library_uuid), r.normalized_path)), r)
            for r in self._db.lidarr.list_requests()
        ]

    def flush(self) -> int:
        """Report queued folders to Lidarr now; returns how many it took.

        Raises:
            ValueError: The connection is off or incomplete, or Lidarr refused.

        """
        try:
            return self._service.flush_now().reported
        except LidarrError as exc:
            raise ValueError(str(exc)) from None
