"""The optional Lidarr connection at run time: reports changed folders and fetches better copies.

Two background threads, both idle while the connection is off:

- the notice thread looks every ``LIDARR_NOTICE_POLL_S`` for folders a conversion changed and
  sends them to Lidarr (``lidarr_notice_comp``); Lidarr being down only delays them;
- the re-acquire thread works off the line of songs someone sent from Curate, one album folder
  at a time: it finds the album in Lidarr and grabs a lossless release, with a pause between
  searches. If Lidarr lacks the artist and the setting allows it, the artist is added and the
  song waits until Lidarr has scanned its folder, which can take hours when Lidarr is busy.

The line is the ``lidarr_requests`` table, so it survives a restart. It stands still while
Lidarr is full, away or unable to search, and goes on by itself.

A file Lidarr has not matched to an album is matched first, when Lidarr's own guess for it is the
same song (``lidarr_guess_comp``); it waits in the same way until Lidarr has taken that in.

Settings are read when used, so turning the connection on or off, or changing its address,
takes effect at the next pass without a restart.
"""

from __future__ import annotations

import logging
import threading
import unicodedata
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.conversion_record_comp import mark_no_better_copy
from nomarr.components.library.file_changed_comp import changed_on_disk
from nomarr.components.lidarr.lidarr_artist_comp import ArtistFolder, exact_matches, new_artist, scan_pending
from nomarr.components.lidarr.lidarr_client_comp import LidarrClient, LidarrError
from nomarr.components.lidarr.lidarr_guess_comp import Guess, confirm_pending, keeps_edition, read_guess
from nomarr.components.lidarr.lidarr_match_comp import FoundTrack, LidarrCatalog
from nomarr.components.lidarr.lidarr_notice_comp import FlushResult, flush_notices
from nomarr.components.lidarr.lidarr_paths_comp import lidarr_paths_for, parse_path_map
from nomarr.components.lidarr.lidarr_release_comp import (
    lossless_releases,
    nothing_lossless_reason,
    owned_edition,
    pick_release,
)
from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_ARTIST_PAUSE_S,
    LIDARR_BLIND_HOLD_S,
    LIDARR_CATALOG_KEEP_S,
    LIDARR_DROPPED_AFTER_S,
    LIDARR_HOLD_S,
    LIDARR_LOOKUP_RETRY_S,
    LIDARR_LOOKUP_TRIES,
    LIDARR_MAX_DOWNLOADS,
    LIDARR_NOTICE_POLL_S,
    LIDARR_SEARCH_PAUSE_S,
    LIDARR_WAITING_POLL_S,
    REQUEST_ARRIVED,
    REQUEST_ARTIST_ADDED,
    REQUEST_CHANGED,
    REQUEST_DROPPED,
    REQUEST_FAILED,
    REQUEST_GRABBED,
    REQUEST_MATCHED,
    REQUEST_NEXT,
    REQUEST_NO_LOSSLESS,
    REQUEST_NOT_IN_LIDARR,
    REQUEST_OTHER_EDITION,
    REQUEST_QUEUED,
    REQUEST_SCANNED,
    REQUEST_TAKEN_IN,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted, LidarrRequestRecord, LidarrSettings, LidarrSong
from nomarr.helpers.time_helper import internal_s

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService

logger = logging.getLogger(__name__)


class _HeldError(Exception):
    """The line cannot move now; the message says why. The songs stay in line."""

    def __init__(self, reason: str, retry_s: float = LIDARR_HOLD_S) -> None:
        super().__init__(reason)
        self.retry_s = retry_s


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
        self._wake = threading.Event()  # something was put in line, or the service stops
        self._threads: list[threading.Thread] = []
        # One folder report at a time (the thread or the Settings button); re-acquire has its own thread.
        self._notices_lock = threading.Lock()
        self._last_search: float | None = None  # when the last album search began
        self._findable: int | None = None  # the last album a search found releases for
        self._last_recheck: float | None = None  # when songs waiting for a new artist were last looked at
        self._missing: dict[int, float] = {}  # albums sent to download but not in Lidarr's queue, and since when
        self._link: tuple[LidarrClient, LidarrSettings, LidarrCatalog, float] | None = None  # with when it was read
        self._stale = False  # Lidarr's artists or files may have changed since the catalog was read
        self._confirmed: set[tuple[str, str]] = set()  # songs whose match was confirmed since something was last sent
        self._recorded: set[tuple[str, str]] = set()  # songs given an outcome in the current re-acquire pass
        self.last_error: str | None = None  # the last pass's failure, for Settings
        self.held: str | None = None  # why the line is standing still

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
            add_artists=bool(get("lidarr_add_artists", False)),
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
        """Put requests a restart interrupted back in line, then start the two threads."""
        interrupted = self._db.lidarr.resume_interrupted_requests()
        if interrupted:
            logger.info("[lidarr] %d interrupted request(s) put back in line", interrupted)
        for name, target in (("lidarr-notices", self._notice_loop), ("lidarr-reacquire", self._reacquire_loop)):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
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

    def submit_albums(self, albums: list[tuple[str, str]]) -> LidarrAccepted:
        """Put the albums sent by hand at the front of the line.

        Each album is named by one of its songs, ``(library_uuid, normalized_path)``, and covers every
        flagged song in its folder, whatever each was flagged for. A song already grabbed, queued or
        being worked on keeps that outcome, so its album is not grabbed again.
        """
        accepted = self._db.lidarr.line_up_albums(albums)
        if accepted.songs:
            self._line_changed()
        return accepted

    def submit_flagged(self, reason: str, search: str) -> LidarrAccepted:
        """Put every song flagged for *reason* matching *search*, and the rest of their albums, in line."""
        accepted = self._db.lidarr.line_up_flagged(reason, search)
        logger.info("[lidarr] %d song(s) in %d album(s) put in line", accepted.songs, accepted.albums)
        self._line_changed()
        return accepted

    def _line_changed(self) -> None:
        self._stale = True  # someone may have changed Lidarr's library just before sending
        self._confirmed.clear()  # sent again: worth another try
        self._wake.set()

    def _reacquire_loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()  # before the line is read, so that songs added from here on are not missed
            try:
                wait = self.run_next()
            except Exception:
                logger.exception("[lidarr] Re-acquire pass failed")
                wait = LIDARR_HOLD_S
            if wait:
                self._wake.wait(wait)

    def run_next(self) -> float:
        """Work on the next album folder in line; returns the seconds until there may be more to do (0: at once)."""
        lidarr = self._db.lidarr
        lidarr.prune_requests()  # a song replaced or dismissed meanwhile needs no search
        try:
            self._recheck_when_due()
            turn = lidarr.next_in_line()
            if turn is None:
                self.held = None
                return LIDARR_WAITING_POLL_S
            self._connect()  # before anything is taken: with Lidarr away the line stays as it is
        except _HeldError as exc:
            self.held = str(exc)
            return LIDARR_HOLD_S
        root = self._library_root(turn.library_uuid)
        songs = [LidarrSong(turn.library_uuid, path, f"{root}/{path}") for path in lidarr.take_folder(turn)]
        try:
            self.process(songs, by_hand=turn.outcome == REQUEST_NEXT, add_artists=turn.outcome != REQUEST_SCANNED)
        except _HeldError as exc:
            self._record(self._unrecorded(songs), None, turn.outcome, None)
            self.held = str(exc)
            return exc.retry_s
        except Exception:
            logger.exception("[lidarr] Sending an album failed")
            self._record(self._unrecorded(songs), None, REQUEST_FAILED, "unexpected error")
        self.held = None
        return 0

    def _connect(self) -> tuple[LidarrClient, LidarrSettings, LidarrCatalog]:
        """The client and catalog for the current settings, read anew when they are old or may be out of date.

        Raises:
            _HeldError: The connection is off or unusable, or Lidarr could not be asked.

        """
        try:
            settings = self.settings()
            if self._link is not None and not self._stale:
                client, linked, catalog, read_at = self._link
                if linked == settings and self._clock() - read_at < LIDARR_CATALOG_KEEP_S:
                    return client, settings, catalog
            if self._link is not None:
                self._link[0].close()
                self._link = None
            self._stale = False
            client, settings = self.client()
            catalog = LidarrCatalog(client, settings.path_map)
        except (LidarrError, ValueError) as exc:
            self.last_error = str(exc)
            raise _HeldError(str(exc)) from None
        self._link = (client, settings, catalog, self._clock())
        return client, settings, catalog

    def _recheck_when_due(self) -> None:
        now = self._clock()
        if self._last_recheck is None or now - self._last_recheck >= LIDARR_WAITING_POLL_S:
            self._last_recheck = now
            self.settle_arrived()
            self.recheck_downloads()
            self.recheck_waiting()

    def settle_arrived(self) -> None:
        """Mark the songs still flagged although a scan took in their new file: the copy that came is no better.

        A new file with another sound loses the flag in the scan, and its request with it. One that sounds the
        same keeps both, and would wait for a scan for ever. A song whose sound was never stored could not be
        compared, so it is not marked.
        """
        for record in self._db.lidarr.list_requests((REQUEST_ARRIVED,)):
            identity = SongIdentity(LibraryIdentity(record.library_uuid), record.normalized_path)
            song = self._db.library.get_song(identity)
            path = f"{self._library_root(record.library_uuid)}/{record.normalized_path}"
            if song is None or not song.chromaprint or changed_on_disk(Path(path), song):
                continue
            mark_no_better_copy(self._db, identity)
            request = LidarrSong(record.library_uuid, record.normalized_path, path)
            self._record([request], record.album_id, REQUEST_TAKEN_IN, None)

    def recheck_downloads(self) -> None:
        """See what became of the downloads that have left Lidarr's queue: arrived, or dropped.

        Lidarr keeps some downloads only in memory, so a restart loses them without a trace. An album
        counts as dropped once it has been missing from the queue for an hour. It has arrived when Lidarr's
        history says that its files were imported since it was sent. Whether a file differs from the last
        scan does not tell: a scan may have taken the new file in already, and an edited tag changes a file
        too. With one song arrived the album was imported, so its other songs are not dropped yet.
        """
        sent: dict[int, list[LidarrRequestRecord]] = defaultdict(list)
        for record in self._db.lidarr.list_requests((REQUEST_GRABBED, REQUEST_QUEUED)):
            if record.album_id is not None:
                sent[record.album_id].append(record)
        if not sent:
            self._missing = {}
            return
        try:
            client, settings = self.client()
        except LidarrError, ValueError:
            self._missing = {}
            return
        try:
            self._settle_downloads(client, settings, sent)
        except LidarrError:
            self._missing = {}  # nothing is known about the time Lidarr was away
        finally:
            client.close()

    def _settle_downloads(
        self, client: LidarrClient, settings: LidarrSettings, sent: dict[int, list[LidarrRequestRecord]]
    ) -> None:
        queued = client.queued_album_ids()
        now = self._clock()
        known = self._missing
        self._missing = {album_id: self._missing.get(album_id, now) for album_id in sent if album_id not in queued}
        for album_id, since in list(self._missing.items()):
            songs = [
                LidarrSong(
                    r.library_uuid, r.normalized_path, f"{self._library_root(r.library_uuid)}/{r.normalized_path}"
                )
                for r in sent[album_id]
            ]
            overdue = now - since >= LIDARR_DROPPED_AFTER_S
            changed = [song for song in songs if self._changed(song)]
            if album_id in known and not changed and not overdue:
                continue  # its history was read when it left the queue
            imported = client.imported_files(album_id, min(r.requested_at for r in sent[album_id]))
            if arrived := self._arrived(client, settings, songs, changed, imported):
                self._record(arrived, album_id, REQUEST_ARRIVED, None)
                self._missing[album_id] = now  # songs that arrive later are seen too, and none is dropped yet
                continue
            if not overdue:
                continue
            self._record(songs, album_id, REQUEST_DROPPED, None)
            logger.warning("[lidarr] Lidarr no longer has the download of album %d and has not imported it", album_id)

    def _arrived(
        self,
        client: LidarrClient,
        settings: LidarrSettings,
        songs: list[LidarrSong],
        changed: list[LidarrSong],
        imported: list[str],
    ) -> list[LidarrSong]:
        """The *songs* whose file Lidarr put in place (*imported*, its paths) or, of an imported album, that *changed*."""
        if not imported:
            return []
        # Without the extension: the old file may have had another one.
        stems = {PurePosixPath(unicodedata.normalize("NFC", path)).with_suffix("") for path in imported}
        root_folders = [str(r["path"]) for r in client.root_folders()]
        arrived = []
        for song in songs:
            root = self._library_root(song.library_uuid)
            held_at = lidarr_paths_for(song.path, root, settings.path_map, root_folders)
            if song in changed or any(PurePosixPath(p).with_suffix("") in stems for p in held_at):
                arrived.append(song)
        return arrived

    def recheck_waiting(self) -> None:
        """Put songs back in line once Lidarr has scanned their new artist or taken in their match.

        Raises:
            _HeldError: Lidarr could not be asked.

        """
        waiting = self._db.lidarr.list_requests((REQUEST_ARTIST_ADDED, REQUEST_MATCHED))
        if not waiting:
            return
        client, _, catalog = self._connect()
        try:
            commands = client.commands()
        except LidarrError as exc:
            self.last_error = str(exc)
            raise _HeldError(str(exc)) from None
        ready = []
        for record in waiting:
            root = self._library_root(record.library_uuid)
            song = LidarrSong(record.library_uuid, record.normalized_path, f"{root}/{record.normalized_path}")
            if record.outcome == REQUEST_MATCHED:
                pending = confirm_pending(commands)
            else:
                folder = catalog.artist_folder(song.path, root)
                pending = folder is not None and scan_pending(commands, folder.path)
            if not pending:
                ready.append(song)
        if ready:
            self._record(ready, None, REQUEST_SCANNED, None)
            self._stale = True  # the scan gave Lidarr files the catalog does not have

    def _library_root(self, library_uuid: str) -> str:
        library = self._db.library.get_library_by_uuid(library_uuid)
        return library.root_path.rstrip("/") if library is not None else ""

    def _record(self, songs: list[LidarrSong], album_id: int | None, outcome: str, detail: str | None) -> None:
        self._db.lidarr.save_requests(
            [LidarrRequestRecord(s.library_uuid, s.normalized_path, album_id, outcome, detail) for s in songs]
        )
        self._recorded.update((s.library_uuid, s.normalized_path) for s in songs)

    def _unrecorded(self, songs: list[LidarrSong]) -> list[LidarrSong]:
        """The songs of this pass not given an outcome yet: a failure must not overwrite one already stored."""
        return [s for s in songs if (s.library_uuid, s.normalized_path) not in self._recorded]

    def _changed(self, song: LidarrSong) -> bool:
        """Whether the song's file is no longer the one Nomarr scanned: a better copy may be there already."""
        stored = self._db.library.get_song(SongIdentity(LibraryIdentity(song.library_uuid), song.normalized_path))
        return stored is None or changed_on_disk(Path(song.path), stored)

    def process(self, songs: list[LidarrSong], *, by_hand: bool = True, add_artists: bool = True) -> None:
        """Find each song's album in Lidarr and grab a lossless release for each distinct album.

        An artist Lidarr lacks is added when the setting is on and *add_artists* is not off for this pass.
        Songs sent *by_hand* are searched even when Lidarr has many downloads waiting.

        Raises:
            _HeldError: Lidarr is full, away or cannot search now; songs without an outcome yet are to be tried again.

        """
        self._recorded = set()
        client, settings, catalog = self._connect()
        changed = [s for s in songs if self._changed(s)]
        self._record(changed, None, REQUEST_CHANGED, None)
        try:
            missing = self._send(client, catalog, self._unrecorded(songs), by_hand=by_hand)
            if missing and not self._stop.is_set():
                self._send_missing(client, catalog, missing, add_artists=add_artists and settings.add_artists)
        except LidarrError as exc:
            self.last_error = str(exc)
            self._record(self._unrecorded(songs), None, REQUEST_FAILED, str(exc))

    def _albums_downloading(self, client: LidarrClient) -> set[int]:
        try:
            return client.queued_album_ids()
        except LidarrError as exc:
            self.last_error = str(exc)
            raise _HeldError(str(exc)) from None

    def _send(
        self, client: LidarrClient, catalog: LidarrCatalog, songs: list[LidarrSong], *, by_hand: bool
    ) -> list[LidarrSong]:
        """Grab the albums of the songs Lidarr has; returns the songs it has no track file for."""
        missing: list[LidarrSong] = []
        by_album: dict[int, list[LidarrSong]] = defaultdict(list)
        found: dict[int, FoundTrack] = {}
        for song in songs:
            track = catalog.find_track(song.path, self._library_root(song.library_uuid))
            if track is None:
                missing.append(song)
                continue
            by_album[track.album_id].append(song)
            found[track.album_id] = track
        queued = self._albums_downloading(client) if by_album else set()
        for album_id, album_songs in by_album.items():
            prior = self._db.lidarr.album_request(album_id, (REQUEST_GRABBED, REQUEST_QUEUED))
            if prior is not None:
                self._record(album_songs, album_id, prior.outcome, prior.detail)
            elif album_id in queued:
                self._record(album_songs, album_id, REQUEST_QUEUED, "Lidarr is already downloading this album")
            elif len(queued) >= LIDARR_MAX_DOWNLOADS and not by_hand:
                msg = f"Lidarr already has {len(queued)} albums to download; more are sent once it has fewer than {LIDARR_MAX_DOWNLOADS}"
                raise _HeldError(msg)
            else:
                self._pause_before_search()
                if self._stop.is_set():
                    break
                self._grab(client, catalog, found[album_id], album_songs)
            if self._stop.is_set():
                break
        return missing

    def _send_missing(
        self, client: LidarrClient, catalog: LidarrCatalog, songs: list[LidarrSong], *, add_artists: bool
    ) -> None:
        """Do what Lidarr needs before it can search for *songs*, which it has no track file for, or say what is wrong.

        A file of an artist it has is matched where its guess is right; a missing artist is added where that is allowed.
        """
        commands = client.commands()
        to_add: dict[str, tuple[ArtistFolder, list[LidarrSong]]] = {}
        unmatched: list[LidarrSong] = []
        for song in songs:
            root = self._library_root(song.library_uuid)
            artist_path = catalog.artist_path(song.path, root)
            if artist_path is not None and scan_pending(commands, artist_path):
                self._record([song], None, REQUEST_ARTIST_ADDED, "the search starts once Lidarr has scanned its folder")
            elif artist_path is not None:
                unmatched.append(song)
            elif not add_artists:
                self._record([song], None, REQUEST_NOT_IN_LIDARR, "add the artist there, then try again")
            else:
                folder = catalog.artist_folder(song.path, root)
                if folder is None or catalog.holds_artists(folder.path):
                    self._record([song], None, REQUEST_NOT_IN_LIDARR, "its folder is not named after one artist")
                else:
                    to_add.setdefault(folder.path, (folder, []))[1].append(song)
        self._confirm_guesses(client, catalog, unmatched)
        for number, (folder, folder_songs) in enumerate(to_add.values()):
            if number:
                self._sleep(LIDARR_ARTIST_PAUSE_S)
            if self._stop.is_set():
                return
            try:
                outcome, detail = self._add_artist(client, catalog, folder)
            except LidarrError as exc:
                self.last_error = str(exc)
                outcome, detail = REQUEST_FAILED, f"{folder.name} could not be added: {exc}"
            self._record(folder_songs, None, outcome, detail)

    def _confirm_guesses(self, client: LidarrClient, catalog: LidarrCatalog, songs: list[LidarrSong]) -> None:
        """Confirm Lidarr's guesses for files it has not matched, or record why that is not possible."""
        by_folder: dict[tuple[int, str], dict[str, LidarrSong]] = defaultdict(dict)
        for song in songs:
            if (song.library_uuid, song.normalized_path) in self._confirmed:
                self._record(
                    [song], None, REQUEST_NOT_IN_LIDARR, "it was told which song this file is, but did not keep it"
                )
                continue
            found = catalog.artist_file(song.path, self._library_root(song.library_uuid))
            if found is None:
                self._record([song], None, REQUEST_NOT_IN_LIDARR, "it has the artist, but not this file")
                continue
            artist_id, path = found
            by_folder[artist_id, str(PurePosixPath(path).parent)][unicodedata.normalize("NFC", path)] = song
        for (artist_id, folder), sent in by_folder.items():
            if self._stop.is_set():
                return
            verdicts = {
                unicodedata.normalize("NFC", str(item.get("path"))): read_guess(item, artist_id)
                for item in client.guesses(folder, artist_id)
            }
            wanted = [v for path, v in verdicts.items() if path in sent and isinstance(v, Guess)]
            others = [v for path, v in verdicts.items() if path not in sent and isinstance(v, Guess)]
            chosen = self._one_edition_each(client, wanted, others)
            if chosen:
                client.confirm_guesses([g.file for g in chosen])
                logger.info("[lidarr] Told Lidarr which songs %d of its unmatched files are", len(chosen))
            taken = {g.path for g in chosen}
            for path, song in sent.items():
                verdict = verdicts.get(path, "it has the artist, but not this file")
                if path in taken:
                    self._confirmed.add((song.library_uuid, song.normalized_path))
                    self._record([song], None, REQUEST_MATCHED, "the search starts once Lidarr has taken that in")
                elif isinstance(verdict, Guess):
                    self._record(
                        [song], None, REQUEST_NOT_IN_LIDARR, "it has other files of this album, from another edition"
                    )
                else:
                    self._record([song], None, REQUEST_NOT_IN_LIDARR, verdict)

    def _one_edition_each(self, client: LidarrClient, wanted: list[Guess], others: list[Guess]) -> list[Guess]:
        """The guesses that can be confirmed together: one edition per album, one file per song.

        *others*, the files of the same folder nobody sent, are confirmed along with *wanted* where they
        belong to the same album. Otherwise the download would leave them behind as second copies.
        """
        editions: dict[int, int] = {}
        for guess in wanted:
            if guess.album_id not in editions and keeps_edition(client.album(guess.album_id), guess.release_id):
                editions[guess.album_id] = guess.release_id
        chosen: dict[int, Guess] = {}
        for guess in (*wanted, *others):
            if editions.get(guess.album_id) == guess.release_id:
                chosen.setdefault(guess.track_id, guess)
        return list(chosen.values())

    def _add_artist(self, client: LidarrClient, catalog: LidarrCatalog, folder: ArtistFolder) -> tuple[str, str]:
        """Add the one artist *folder* is named after, unmonitored; returns the outcome and its reason."""
        matches = exact_matches(self._find_artists(client, folder.name), folder.name)
        if not matches:
            return REQUEST_NOT_IN_LIDARR, f"no artist is called exactly {folder.name}, so none was added"
        if len(matches) > 1:
            return REQUEST_NOT_IN_LIDARR, f"several artists are called {folder.name}; add the right one there"
        if catalog.has_artist_id(str(matches[0]["foreignArtistId"])):
            return REQUEST_NOT_IN_LIDARR, f"it has {folder.name} in another folder"
        client.add_artist(new_artist(matches[0], folder))
        self._stale = True  # the next album of this artist must find it
        logger.info("[lidarr] Added an artist to Lidarr, unmonitored: %s", folder.name)
        return REQUEST_ARTIST_ADDED, "the search starts once Lidarr has scanned its folder"

    def _find_artists(self, client: LidarrClient, name: str) -> list[dict[str, Any]]:
        for _ in range(LIDARR_LOOKUP_TRIES - 1):
            try:
                return client.find_artists(name)
            except LidarrError:
                self._sleep(LIDARR_LOOKUP_RETRY_S)
        return client.find_artists(name)

    def _pause_before_search(self) -> None:
        """Keep ``pause_s`` between two album searches, also across a hold."""
        if self._last_search is None:
            return
        wait = self._pause_s - (self._clock() - self._last_search)
        if wait > 0:
            self._sleep(wait)

    def _search(self, client: LidarrClient, album_id: int) -> list[dict[str, Any]]:
        self._last_search = self._clock()
        releases = client.releases(album_id)
        if releases:
            self._findable = album_id
        return releases

    def _check_searches_work(self, client: LidarrClient, catalog: LidarrCatalog, album_id: int) -> None:
        """After an empty search for *album_id*, make sure that Lidarr's searches find anything at all.

        An indexer whose login has expired answers every search with nothing, and Lidarr reports no
        error. So albums that should be found are searched too, until one is.

        Raises:
            _HeldError: Lidarr has paused its indexers, or none of those albums was found either.

        """
        if client.indexers_paused():
            msg = "Lidarr has paused all its indexers after errors, so its searches find nothing"
            raise _HeldError(msg)
        known = [] if self._findable is None else [self._findable]
        controls = [a for a in dict.fromkeys([*known, *catalog.control_albums()]) if a != album_id]
        for control in controls:
            self._pause_before_search()
            if self._stop.is_set():
                msg = "Nomarr is stopping"
                raise _HeldError(msg)
            try:
                if self._search(client, control):
                    return
            except LidarrError as exc:
                self.last_error = str(exc)
        if controls:
            msg = (
                "Lidarr's searches find nothing, not even for albums that should be there; "
                "check the indexers in Lidarr and their logins"
            )
            raise _HeldError(msg, LIDARR_BLIND_HOLD_S)

    def _grab(self, client: LidarrClient, catalog: LidarrCatalog, track: FoundTrack, songs: list[LidarrSong]) -> None:
        album_id = track.album_id
        try:
            edition = owned_edition(client.album(album_id))
            releases = self._search(client, album_id)
            if not releases:
                self._check_searches_work(client, catalog, album_id)
            pick = pick_release(releases, track.artist_name, edition)
            lossless = len(lossless_releases(releases))
            if pick is None and lossless:
                reason = (
                    f"{lossless} lossless {'release' if lossless == 1 else 'releases'} found, but not of {edition.name}"
                )
                self._record(songs, album_id, REQUEST_OTHER_EDITION, reason)
                return
            if pick is None:
                self._record(songs, album_id, REQUEST_NO_LOSSLESS, nothing_lossless_reason(releases))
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
