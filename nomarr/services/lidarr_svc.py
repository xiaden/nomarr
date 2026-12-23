"""The optional Lidarr connection at run time: reports changed folders and fetches better copies.

Two background threads, both idle while the connection is off:

- the notice thread looks every ``LIDARR_NOTICE_POLL_S`` for folders a conversion changed and
  sends them to Lidarr (``lidarr_notice_comp``); Lidarr being down only delays them;
- the re-acquire thread takes the songs someone sent from Curate, finds each one's album in
  Lidarr and grabs a lossless release, one album at a time with a pause between searches.

Settings are read when used, so turning the connection on or off, or changing its address,
takes effect at the next pass without a restart.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.components.lidarr.lidarr_client_comp import LidarrClient, LidarrError
from nomarr.components.lidarr.lidarr_match_comp import FoundTrack, LidarrCatalog
from nomarr.components.lidarr.lidarr_notice_comp import FlushResult, flush_notices
from nomarr.components.lidarr.lidarr_paths_comp import parse_path_map
from nomarr.components.lidarr.lidarr_release_comp import pick_release
from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_NOTICE_POLL_S,
    LIDARR_SEARCH_PAUSE_S,
    REQUEST_FAILED,
    REQUEST_GRABBED,
    REQUEST_NO_LOSSLESS,
    REQUEST_NOT_IN_LIDARR,
    REQUEST_QUEUED,
    REQUEST_SEARCHING,
)
from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord, LidarrSettings, LidarrSong
from nomarr.helpers.time_helper import internal_s

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Job:
    songs: list[LidarrSong]
    force: bool


_STOP = object()


class LidarrService:
    """Runs the Lidarr connection's background work."""

    def __init__(
        self,
        db: Database,
        config_service: ConfigService,
        *,
        pause_s: float = LIDARR_SEARCH_PAUSE_S,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._db = db
        self._config = config_service
        self._pause_s = pause_s
        self._stop = threading.Event()
        self._sleep = sleep or self._stop.wait
        self._clock = clock or (lambda: float(internal_s().value))
        self._jobs: queue.Queue[object] = queue.Queue()
        self._threads: list[threading.Thread] = []
        # One folder report at a time (the thread or the Settings button); re-acquire has its own thread.
        self._notices_lock = threading.Lock()
        self._last_search: float | None = None  # when the last album search began, across jobs
        self._recorded: set[tuple[str, str]] = set()  # songs given an outcome in the current re-acquire pass
        self.last_error: str | None = None  # the last pass's failure, for Settings

    # -- settings ----------------------------------------------------------

    def settings(self) -> LidarrSettings:
        """The connection as set in Settings.

        Raises:
            ValueError: The path mapping cannot be read.

        """
        get = self._config.get
        return LidarrSettings(
            enabled=bool(get("lidarr_enabled", False)),
            url=str(get("lidarr_url", "") or "").strip(),
            api_key=str(get("lidarr_api_key", "") or ""),
            path_map=parse_path_map(str(get("lidarr_path_map", "") or "")),
        )

    def client(self) -> tuple[LidarrClient, LidarrSettings]:
        """A client for the current settings.

        Raises:
            LidarrError: The connection is off, or its address or key is missing or unusable.
            ValueError: The path mapping cannot be read.

        """
        settings = self.settings()
        if not settings.enabled:
            msg = "The Lidarr connection is off"
            raise LidarrError(msg)
        return LidarrClient(settings.url, settings.api_key), settings

    # -- life cycle --------------------------------------------------------

    def start(self) -> None:
        """Fail requests a restart interrupted, then start the two threads."""
        interrupted = self._db.lidarr.fail_interrupted_requests("Nomarr restarted while this was being sent")
        if interrupted:
            logger.info("[lidarr] %d interrupted request(s) marked failed", interrupted)
        for name, target in (("lidarr-notices", self._notice_loop), ("lidarr-reacquire", self._reacquire_loop)):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        self._jobs.put(_STOP)
        for thread in self._threads:
            thread.join(timeout=5)

    # -- folder notices ----------------------------------------------------

    def flush_now(self) -> FlushResult:
        """Send due folders to Lidarr now (also what the notice thread does each pass).

        Raises:
            LidarrError: The connection is off or unusable.

        """
        client, settings = self.client()
        try:
            with self._notices_lock:
                result = flush_notices(self._db, client, settings.path_map)
        finally:
            client.close()
        self.last_error = result.error
        return result

    def _notice_loop(self) -> None:
        while not self._stop.wait(LIDARR_NOTICE_POLL_S):
            try:
                if self.settings().usable and self._db.lidarr.count_queued_folders():
                    self.flush_now()
            except (LidarrError, ValueError) as exc:
                self.last_error = str(exc)
            except Exception:
                logger.exception("[lidarr] Notice pass failed")

    # -- re-acquire --------------------------------------------------------

    def submit(self, songs: list[LidarrSong], *, force: bool = False) -> int:
        """Queue songs to be sent to Lidarr; they show as ``searching`` at once. Returns how many were queued.

        Without *force* a song already grabbed or queued keeps that outcome, so its album is not grabbed again.
        """
        if not songs:
            return 0
        self._db.lidarr.save_requests(
            [LidarrRequestRecord(s.library_uuid, s.normalized_path, None, REQUEST_SEARCHING, None) for s in songs],
            keep=() if force else (REQUEST_GRABBED, REQUEST_QUEUED),
        )
        self._jobs.put(_Job(songs, force))
        return len(songs)

    def _reacquire_loop(self) -> None:
        while True:
            job = self._jobs.get()
            if not isinstance(job, _Job) or self._stop.is_set():
                return
            try:
                self.process(job.songs, force=job.force)
            except Exception:
                logger.exception("[lidarr] Re-acquire pass failed")
                try:
                    self._record(self._unrecorded(job.songs), None, REQUEST_FAILED, "unexpected error")
                except Exception:
                    logger.exception("[lidarr] Could not record the failed re-acquire pass")

    def _record(self, songs: list[LidarrSong], album_id: int | None, outcome: str, detail: str | None) -> None:
        self._db.lidarr.save_requests(
            [LidarrRequestRecord(s.library_uuid, s.normalized_path, album_id, outcome, detail) for s in songs]
        )
        self._recorded.update((s.library_uuid, s.normalized_path) for s in songs)

    def _unrecorded(self, songs: list[LidarrSong]) -> list[LidarrSong]:
        """The songs of this pass not given an outcome yet: a failure must not overwrite one already stored."""
        return [s for s in songs if (s.library_uuid, s.normalized_path) not in self._recorded]

    def process(self, songs: list[LidarrSong], *, force: bool = False) -> None:
        """Find each song's album in Lidarr and grab a lossless release for each distinct album."""
        self._recorded = set()
        try:
            client, settings = self.client()
        except (LidarrError, ValueError) as exc:
            self._record(songs, None, REQUEST_FAILED, str(exc))
            return
        try:
            self._send(client, LidarrCatalog(client, settings.path_map), songs, force=force)
        except LidarrError as exc:
            self.last_error = str(exc)
            self._record(self._unrecorded(songs), None, REQUEST_FAILED, str(exc))
        finally:
            client.close()

    def _send(self, client: LidarrClient, catalog: LidarrCatalog, songs: list[LidarrSong], *, force: bool) -> None:
        roots: dict[str, str] = {}
        by_album: dict[int, list[LidarrSong]] = defaultdict(list)
        found: dict[int, FoundTrack] = {}
        for song in songs:
            if song.library_uuid not in roots:
                library = self._db.library.get_library_by_uuid(song.library_uuid)
                roots[song.library_uuid] = library.root_path if library is not None else ""
            track = catalog.find_track(song.path, roots[song.library_uuid])
            if track is None:
                self._record([song], None, REQUEST_NOT_IN_LIDARR, "Lidarr has no track file at this path")
                continue
            by_album[track.album_id].append(song)
            found[track.album_id] = track
        queued = client.queued_album_ids() if by_album else set()
        for album_id, album_songs in by_album.items():
            prior = None if force else self._db.lidarr.album_request(album_id, (REQUEST_GRABBED, REQUEST_QUEUED))
            if prior is not None:
                self._record(album_songs, album_id, prior.outcome, prior.detail)
            elif album_id in queued:
                self._record(album_songs, album_id, REQUEST_QUEUED, "Lidarr is already downloading this album")
            else:
                self._pause_before_search()
                if self._stop.is_set():
                    return
                self._grab(client, found[album_id], album_songs)
            if self._stop.is_set():
                return

    def _pause_before_search(self) -> None:
        """Keep ``pause_s`` between two album searches, also when they belong to different jobs."""
        if self._last_search is None:
            return
        wait = self._pause_s - (self._clock() - self._last_search)
        if wait > 0:
            self._sleep(wait)

    def _grab(self, client: LidarrClient, track: FoundTrack, songs: list[LidarrSong]) -> None:
        album_id = track.album_id
        try:
            title = str(client.album(album_id).get("title", ""))
            self._last_search = self._clock()
            releases = client.releases(album_id)
            pick = pick_release(releases, track.artist_name, title)
            if pick is None:
                self._record(songs, album_id, REQUEST_NO_LOSSLESS, f"{len(releases)} releases found, none lossless")
                return
            client.grab(str(pick["guid"]), int(pick["indexerId"]))
        except LidarrError as exc:
            self.last_error = str(exc)
            self._record(songs, album_id, REQUEST_FAILED, str(exc))
            return
        except AttributeError, KeyError, TypeError, ValueError:
            logger.exception("[lidarr] Unreadable answer about album %d", album_id)
            self._record(songs, album_id, REQUEST_FAILED, "Lidarr's answer about this album could not be read")
            return
        self._record(songs, album_id, REQUEST_GRABBED, str(pick.get("title", "")))
