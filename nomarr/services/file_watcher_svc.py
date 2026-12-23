"""File system watcher service for automatic library scanning.

This service monitors library directories for changes and triggers
library scans via LibraryFacade. It implements debouncing to batch
rapid changes and avoid excessive scanning.

Watch Modes:
- 'event': Real-time filesystem events via watchdog (default)
  - Fast response time (2-5 seconds)
  - May not work reliably on network mounts (NFS/SMB/CIFS)
- 'poll': Periodic full-library scans
  - Slower response time (30-120 seconds)
  - Reliable on network mounts
  - Conservative default: 60 seconds

Architecture:
- One Observer (event mode) or polling thread (poll mode) per library
- Events/scans are debounced (configurable quiet period)
- Only relevant file types are processed (audio, playlists, artwork)
- Triggers full library scans; folder-level caching in the scan workflow
  handles incremental optimization
- Calls LibraryFacade.start_quick_scan() / start_full_scan() - NO direct persistence access

CRITICAL (event mode): Watchdog callbacks run on background threads.
All state mutations use threading primitives (Lock, Event, Timer) for thread safety.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from nomarr.components.library import get_library_watch_config, list_watchable_libraries
from nomarr.components.library.update_library_metadata_comp import UpdateLibraryMetadataComp
from nomarr.helpers.constants.file_watcher import WATCHER_CONFLICT_RETRY_SECONDS, WATCHER_RESYNC_SECONDS
from nomarr.helpers.exceptions import (
    FilesystemError,
    LibraryAlreadyScanningError,
    LibraryNotFoundError,
    LibraryOperationConflict,
)
from nomarr.helpers.fs_contract import probe_fact
from nomarr.helpers.time_helper import InternalSeconds, internal_ms, internal_s

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService

logger = logging.getLogger(__name__)


class LibraryEventHandler(FileSystemEventHandler):
    """Handles file system events for a single library."""

    # File extensions we care about
    AUDIO_EXTENSIONS: ClassVar[set[str]] = {
        ".mp3",
        ".flac",
        ".m4a",
        ".ogg",
        ".opus",
        ".wav",
        ".aac",
        ".wv",
        ".ape",
        ".aiff",
        ".aif",
    }
    PLAYLIST_EXTENSIONS: ClassVar[set[str]] = {".m3u", ".m3u8", ".pls"}
    IMAGE_EXTENSIONS: ClassVar[set[str]] = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

    def __init__(
        self,
        library_id: str,
        library_root: Path,
        callback: Callable[[str, str], None],
    ) -> None:
        super().__init__()
        self.library_id = library_id
        self.library_root = library_root
        self.callback = callback

    # Events that can change library content. Opening a file or closing it
    # without writing (as every scan does) must not trigger another scan.
    _CONTENT_EVENTS = frozenset({"created", "modified", "deleted", "moved", "closed"})

    def on_any_event(self, event: FileSystemEvent) -> None:
        """Forward content changes to relevant library files."""
        if event.is_directory or event.event_type not in self._CONTENT_EVENTS:
            return
        # A move is a change at both ends; checking the destination catches
        # files installed by atomic rename from an ignored temp name (#196).
        paths = [event.src_path]
        if event.event_type == "moved":
            paths.append(getattr(event, "dest_path", ""))
        for raw in paths:
            if not raw:
                continue
            path = Path(raw.decode() if isinstance(raw, bytes) else raw)
            if not self._is_relevant_file(path) or self._is_ignored_file(path):
                continue
            try:
                relative_path = path.relative_to(self.library_root)
            except ValueError:
                logger.warning("Event path %s not under library root %s", path, self.library_root)
                continue
            logger.debug("File event: %s - %s", event.event_type, relative_path)
            self.callback(self.library_id, str(relative_path))

    def _is_relevant_file(self, path: Path) -> bool:
        """Check if file type is relevant for scanning."""
        suffix = path.suffix.lower()
        return suffix in self.AUDIO_EXTENSIONS or suffix in self.PLAYLIST_EXTENSIONS or suffix in self.IMAGE_EXTENSIONS

    def _is_ignored_file(self, path: Path) -> bool:
        """Check if file should be ignored."""
        name = path.name

        # Hidden files
        if name.startswith("."):
            return True

        # Temp files
        if name.endswith((".tmp", "~")):
            return True

        # OS-specific
        return name in {".DS_Store", "Thumbs.db", "desktop.ini"}


class FileWatcherService:
    """Manages file system watchers for all libraries.

    This service is responsible for:
    1. Starting/stopping watchers per library
    2. Debouncing events (configurable quiet period)
    3. Triggering full library scans via LibraryFacade

    It does NOT:
    - Make domain decisions (when to scan, what to process)
    - Trigger ML/tagging pipelines (those are manual)

    Watch Modes:
    - 'event' (default): Real-time filesystem events via watchdog
    - 'poll': Periodic full-library scans (network-mount-safe)

    Thread Safety:
    - Event mode: Watchdog callbacks execute on background threads
    - Uses one lock (a Condition) for the pending library ids and the debounce deadline
    - Uses threading.Event for polling loop cancellation
    - Uses one daemon debounce thread, started by the first event after a quiet period
    """

    def __init__(
        self,
        db: Database,
        pipeline: LibraryPipelineService,
        debounce_seconds: float = 2.0,
        polling_interval_seconds: float = 300.0,
    ) -> None:
        """Initialise the FileWatcherService.

        Args:
            db: PostgreSQL database handle.
            pipeline: Pipeline service that runs the scans the watcher triggers.
            debounce_seconds: Quiet period before triggering a scan after file events.
            polling_interval_seconds: Interval between polls when using poll watch mode.

        """
        self._db = db
        self._pipeline = pipeline
        # Watch settings each running watcher was started with: name -> (mode, root).
        self._watching: dict[str, tuple[str, str]] = {}
        self.debounce_seconds = debounce_seconds
        self.polling_interval_seconds = polling_interval_seconds

        # Active watchers (event mode: Observer, poll mode: Thread)
        self.observers: dict[str, Any] = {}  # Observer | Thread

        # Debouncing state (thread-safe). Events only record a library id and push the deadline
        # forward; one thread waits for the quiet period, so memory and threads do not grow with events.
        self._lock = threading.Condition()
        self._pending_libraries: set[str] = set()  # libraries with events since the last scan
        self._pending_events = 0  # events behind _pending_libraries (for the log line only)
        self._firing_libraries: set[str] = set()  # taken for scanning, not yet scanned
        self._debounce_deadline: float | None = None  # internal_ms() clock, in seconds, at the end of the quiet period
        self._debounce_thread: threading.Thread | None = None

        # Polling state
        self.last_poll_time: dict[str, InternalSeconds] = {}
        self._stop_events: dict[str, threading.Event] = {}  # per-library cancellation

        # Libraries scheduled for cleanup (when not found)
        self._pending_cleanups: set[str] = set()

        # Self-repair: a timer re-runs the reconcile so a watcher that could not start (mount not
        # up yet) or died is brought back. ``stop_all`` pauses it until the next explicit sync.
        self._resync_lock = threading.Lock()
        self._resync_timer: threading.Timer | None = None
        self._resync_paused = False
        self._start_failed: set[str] = set()  # libraries whose failed start was already logged

        logger.debug(
            f"FileWatcherService initialized (debounce={debounce_seconds}s, poll_interval={polling_interval_seconds}s)",
        )

    def sync_watchers(self) -> None:
        """Reconcile running watchers with library settings (the DB is the source of truth).

        Starts watchers for watchable libraries, stops them for libraries that
        were removed, renamed, disabled or set to ``off``, and restarts any
        whose watch mode or root path changed (#172, #184) or whose watcher has
        died. Call after any library create, update or delete. It also re-arms
        a timer that repeats the reconcile, so a library whose root was not
        mounted at startup is watched once it appears.
        """
        self._resync_paused = False
        self._reconcile()

    def _reconcile(self) -> None:
        try:
            watchable = {
                lib["id"]: (str(lib["watch_mode"]), str(lib["root_path"])) for lib in list_watchable_libraries(self._db)
            }
            self._stop_changed_watchers(watchable)
            self._start_missing_watchers(watchable)
        except Exception:
            self._arm_resync(True)  # a database error says nothing about which libraries are watchable
            raise
        self._arm_resync(bool(watchable))

    def _stop_changed_watchers(self, watchable: dict[str, tuple[str, str]]) -> None:
        for library_id in list(self.observers.keys()):
            if library_id not in watchable or self._watching.get(library_id) != watchable[library_id]:
                logger.info("Library %s watch settings changed or removed; stopping watcher", library_id)
                self.stop_watching_library(library_id)
            elif not self._watcher_alive(self.observers[library_id]):
                logger.warning("Watcher for library %s is no longer running; restarting it", library_id)
                self.stop_watching_library(library_id)
        self._start_failed.intersection_update(watchable)

    @staticmethod
    def _watcher_alive(watcher: Any) -> bool:
        """True while a poll thread, or an event observer and all its emitters, still run."""
        if not watcher.is_alive():
            return False
        return all(emitter.is_alive() for emitter in getattr(watcher, "emitters", ()))

    def _start_missing_watchers(self, watchable: dict[str, tuple[str, str]]) -> None:
        for library_id in watchable:
            if library_id in self.observers:
                continue
            try:
                self.start_watching_library(library_id)
                self._start_failed.discard(library_id)
            except FilesystemError as e:
                # Logged once per outage: the timer retries every minute until the root is back.
                log = logger.debug if library_id in self._start_failed else logger.warning
                self._start_failed.add(library_id)
                log(
                    "Could not start watcher for library %s (presence=%s kind=%s errno=%s detail=%s)",
                    library_id,
                    e.fact.presence,
                    e.fact.kind,
                    e.fact.errno,
                    e.fact.detail,
                )
            except ValueError as e:
                logger.warning("Could not start watcher for library %s: %s", library_id, e)
            except Exception as e:
                logger.error("Failed to start watcher for library %s: %s", library_id, e, exc_info=True)

    def _arm_resync(self, any_watchable: bool) -> None:
        """Schedule the next reconcile while any library is watchable (and nothing paused it)."""
        with self._resync_lock:
            if self._resync_timer is not None:
                self._resync_timer.cancel()
                self._resync_timer = None
            if not any_watchable or self._resync_paused:
                return
            timer = threading.Timer(WATCHER_RESYNC_SECONDS, self._resync_tick)
            timer.daemon = True
            timer.name = "file-watcher-resync"
            self._resync_timer = timer
            timer.start()

    def _resync_tick(self) -> None:
        if self._resync_paused:
            return
        try:
            self._reconcile()
        except Exception:
            logger.exception("File watcher resync failed; retrying later")

    def _schedule_cleanup(self, library_id: str) -> None:
        """Schedule a library for cleanup (called from polling loop when library not found)."""
        self._pending_cleanups.add(library_id)
        # Cleanup is synchronous, but stop_watching_library avoids joining the
        # polling thread when this method is called from that thread.
        self._do_cleanup(library_id)

    def _do_cleanup(self, library_id: str) -> None:
        """Actually stop watching a library."""
        if library_id in self._pending_cleanups:
            self._pending_cleanups.discard(library_id)
            if library_id in self.observers:
                self.stop_watching_library(library_id)

    def start_watching_library(self, library_id: str) -> None:
        """Start watching a library for changes.

        If already watching, restarts the watcher.

        Watch mode is determined by the library's watch_mode field:
        - 'off': No watching (method returns without starting)
        - 'event': Real-time watchdog observer
        - 'poll': Periodic polling loop

        Args:
            library_id: Library database ID

        Raises:
            ValueError: If library not found or path invalid

        """
        # Get library info (resolve by natural name, mechanism A)
        library = self._db.library.get_library_by_name(library_id)
        if library is None:
            msg = f"Library {library_id} not found"
            raise ValueError(msg)

        library_config = get_library_watch_config(self._db, library)
        if not library_config:
            msg = f"Library {library_id} not found"
            raise ValueError(msg)

        library_root = Path(library_config["root_path"])
        root_fact = probe_fact(library_root)
        if root_fact.presence != "present":
            # Generic, path-free message; the fact carries server-side detail (D-B9).
            msg = "Library path is not accessible"
            raise FilesystemError(msg, fact=root_fact) from None

        # Get watch mode from library config (default to 'off')
        watch_mode = library_config.get("watch_mode", "off")

        # If watch_mode is 'off', don't start anything
        if watch_mode == "off":
            logger.info(f"Watch mode is 'off' for library {library_id}, skipping watcher")
            return

        # Stop existing watcher if any
        if library_id in self.observers:
            logger.info(f"Stopping existing watcher for library {library_id}")
            self.stop_watching_library(library_id)

        # Branch on watch mode from library config
        if watch_mode == "event":
            self._start_event_watching(library_id, library_root)
        elif watch_mode == "poll":
            self._start_polling_library(library_id)
        else:
            # Should not reach here if validation is correct, but log just in case
            logger.warning(f"Unknown watch_mode '{watch_mode}' for library {library_id}, skipping")
            return
        self._watching[library_id] = (str(watch_mode), str(library_config["root_path"]))

    def _start_event_watching(self, library_id: str, library_root: Path) -> None:
        """Start event-based watching with watchdog Observer.

        Args:
            library_id: Library database ID
            library_root: Absolute path to library root

        """
        # Create handler
        handler = LibraryEventHandler(
            library_id=library_id,
            library_root=library_root,
            callback=self._on_file_change,
        )

        # Create and start observer
        observer = Observer()
        observer.schedule(handler, str(library_root), recursive=True)
        observer.start()

        self.observers[library_id] = observer
        logger.info(f"Started event-based watching for library {library_id} at {library_root}")

    def _start_polling_library(self, library_id: str) -> None:
        """Start polling-based watching with periodic full-library scans.

        Network-mount-safe alternative to event-based watching.
        Uses a daemon thread for the polling loop.

        Args:
            library_id: Library database ID

        """
        # Initialize last poll time to now (so first poll happens after interval)
        self.last_poll_time[library_id] = internal_s()

        # Create per-library stop event for cancellation
        self._stop_events[library_id] = threading.Event()

        # Start polling in a daemon thread
        thread = threading.Thread(
            target=self._polling_loop,
            args=(library_id,),
            daemon=True,
            name=f"poll-{library_id}",
        )
        thread.start()
        self.observers[library_id] = thread

        logger.info(
            f"Started polling-based watching for library {library_id} (interval={self.polling_interval_seconds}s)",
        )

    def _polling_loop(self, library_id: str) -> None:
        """Periodic polling loop for one library.

        Runs until the stop event is set. Triggers full-library scan at fixed intervals.
        Validates library still exists and is watchable before each scan.

        Args:
            library_id: Library database ID

        """
        stop_event = self._stop_events.get(library_id)
        if stop_event is None:
            return

        while not stop_event.is_set():
            # Sleep in small increments so we can respond to cancellation quickly
            if stop_event.wait(timeout=self.polling_interval_seconds):
                # Stop event was set during sleep — exit cleanly
                break

            try:
                # Validate library still exists and should be watched
                library = self._db.library.get_library_by_name(library_id)
                if library is None:
                    logger.info(f"Library {library_id} no longer exists, stopping watcher")
                    self._schedule_cleanup(library_id)
                    return

                library_config = get_library_watch_config(self._db, library)
                if not library_config:
                    logger.info(f"Library {library_id} no longer exists, stopping watcher")
                    self._schedule_cleanup(library_id)
                    return

                watch_mode = library_config.get("watch_mode", "off")
                if watch_mode == "off" or not library_config.get("is_enabled", True):
                    logger.info(f"Library {library_id} watch_mode is '{watch_mode}' or disabled, stopping watcher")
                    self._schedule_cleanup(library_id)
                    return

                # Update last poll time
                self.last_poll_time[library_id] = internal_s()

                logger.debug(f"Polling library {library_id}: triggering quick scan")

                try:
                    self._pipeline.start_scan(library)
                except LibraryNotFoundError:
                    logger.warning(f"Library {library_id} no longer exists, stopping watcher")
                    self._schedule_cleanup(library_id)
                    return
                except LibraryAlreadyScanningError, LibraryOperationConflict:
                    logger.debug(
                        "Library %s lifecycle admission conflicted; skipping this poll",
                        library_id,
                    )
                    # Benign race: watcher work remains resumable and polling continues.
                    continue
                except Exception as e:
                    logger.error(f"Failed to trigger poll scan for library {library_id}: {e}", exc_info=True)
            except Exception as e:
                # A database or filesystem error must not end the loop: the library would stay
                # unpolled while the watcher still looks alive.
                logger.error(f"Poll of library {library_id} failed; trying again next interval: {e}", exc_info=True)

        logger.info(f"Polling loop stopped for library {library_id}")

    def stop_watching_library(self, library_id: str) -> None:
        """Stop watching a library.

        Handles event-based (Observer) and polling thread (threading.Thread) modes.

        Args:
            library_id: Library database ID

        """
        if library_id not in self.observers:
            logger.warning(f"No watcher found for library {library_id}")
            return

        watcher = self.observers[library_id]

        # Check watcher type and stop appropriately
        if isinstance(watcher, threading.Thread):
            # Polling mode: signal the thread to stop via event
            stop_event = self._stop_events.pop(library_id, None)
            if stop_event is not None:
                stop_event.set()
            # A polling loop can discover that its library was deleted or
            # disabled and clean itself up.  Joining the current thread raises
            # RuntimeError and leaves the watcher state partially cleaned up.
            if watcher is not threading.current_thread():
                watcher.join(timeout=5.0)
            if library_id in self.last_poll_time:
                del self.last_poll_time[library_id]
        else:
            # Event mode: stop the observer
            watcher.stop()
            watcher.join(timeout=5.0)

        del self.observers[library_id]
        self._watching.pop(library_id, None)

        # Drop this library from the debounce so no scan starts after the watcher is gone.
        self._drop_pending(library_id)

        logger.info(f"Stopped watching library {library_id}")

    def stop_all(self) -> None:
        """Stop all watchers (for shutdown)."""
        logger.info("Stopping all file watchers")
        with self._resync_lock:
            self._resync_paused = True
            if self._resync_timer is not None:
                self._resync_timer.cancel()
                self._resync_timer = None
        for library_id in list(self.observers.keys()):
            self.stop_watching_library(library_id)

    def switch_watch_mode(self, library_id: str, new_mode: str) -> None:
        """Switch watch mode for a library at runtime.

        Stops the existing watcher (if any), updates the library's watch_mode
        in the database, then starts the new mode (unless 'off').

        Idempotent - safe to call multiple times with the same mode.

        Args:
            library_id: Library database ID
            new_mode: New watch mode ('off', 'event', or 'poll')

        Raises:
            ValueError: If library not found or new_mode is invalid

        """
        # Validate mode
        if new_mode not in ("off", "event", "poll"):
            msg = f"Invalid watch_mode: {new_mode}. Must be 'off', 'event', or 'poll'"
            raise ValueError(msg)

        # Verify library exists (resolve by natural name, mechanism A)
        library = self._db.library.get_library_by_name(library_id)
        if library is None:
            msg = f"Library {library_id} not found"
            raise ValueError(msg)

        # Stop existing watcher if any
        if library_id in self.observers:
            logger.info(f"Stopping existing watcher for library {library_id} before mode switch")
            self.stop_watching_library(library_id)
        self._drop_pending(library_id)

        # Update watch_mode in database
        UpdateLibraryMetadataComp(self._db).update(library, watch_mode=new_mode)
        logger.info(f"Updated library {library_id} watch_mode to '{new_mode}'")

        # Start new mode if not 'off'
        if new_mode != "off":
            self.start_watching_library(library_id)
        else:
            logger.info(f"Watch mode is 'off' for library {library_id}, no watcher started")

    def _drop_pending(self, library_id: str) -> None:
        """Forget the library's pending events, including a scan the debounce thread has already taken."""
        with self._lock:
            self._pending_libraries.discard(library_id)
            self._firing_libraries.discard(library_id)

    def _on_file_change(self, library_id: str, _relative_path: str) -> None:
        """Handle file change event from watchdog thread.

        CRITICAL: This runs on a watchdog background thread. It records the library id,
        pushes the quiet-period deadline forward and makes sure the one debounce thread runs.
        The path is not kept: a scan covers the whole library.

        Args:
            library_id: Library database ID
            _relative_path: Path relative to library root (unused)

        """
        with self._lock:
            self._pending_libraries.add(library_id)
            self._pending_events += 1
            self._debounce_deadline = internal_ms().value / 1000 + self.debounce_seconds
            if self._debounce_thread is None:
                self._debounce_thread = threading.Thread(
                    target=self._debounce_loop, daemon=True, name="file-watcher-debounce"
                )
                self._debounce_thread.start()
            self._lock.notify()

    def _debounce_loop(self) -> None:
        """The one debounce thread: scan the affected libraries once a quiet period has passed.

        Exits when nothing is pending; the next event starts it again. An event that arrives
        while scans are being started sets a new deadline, which this loop picks up.
        """
        while True:
            with self._lock:
                while True:
                    if not self._pending_libraries:
                        self._debounce_deadline = None
                        self._debounce_thread = None
                        return
                    remaining = (self._debounce_deadline or 0.0) - internal_ms().value / 1000
                    if remaining <= 0:
                        break
                    self._lock.wait(timeout=remaining)
                self._firing_libraries = set(self._pending_libraries)
                events = self._pending_events
                self._pending_libraries.clear()
                self._pending_events = 0
                self._debounce_deadline = None
                count = len(self._firing_libraries)
            logger.info(f"Debounce fired: {events} file events across {count} library/libraries")
            self._scan_firing_libraries()

    def _scan_firing_libraries(self) -> None:
        """Start a scan for each taken library that is still watched.

        Folder-level caching in the scan workflow ensures only changed folders are re-scanned.
        A scan refused because the library is busy (scanning, writing tags) is queued again
        after ``WATCHER_CONFLICT_RETRY_SECONDS``: the files that changed may lie in a folder the
        running work has already passed, and no further event is guaranteed.
        """
        while True:
            with self._lock:
                if not self._firing_libraries:
                    return
                library_id = self._firing_libraries.pop()
            try:
                library = self._db.library.get_library_by_name(library_id)
                if library is None:
                    logger.error(f"Library {library_id} not found during debounce scan")
                    continue
                self._pipeline.start_scan(library)
            except LibraryOperationConflict, LibraryAlreadyScanningError:
                logger.info(
                    "Watcher scan for library %s refused (library busy); trying again in %.0f s",
                    library_id,
                    WATCHER_CONFLICT_RETRY_SECONDS,
                )
                self._requeue(library_id, WATCHER_CONFLICT_RETRY_SECONDS)
            except Exception as e:
                logger.error(f"Failed to trigger scan for library {library_id}: {e}", exc_info=True)

    def _requeue(self, library_id: str, delay_seconds: float) -> None:
        """Put a library back among the pending ones with a new deadline, if it is still watched."""
        with self._lock:
            if library_id not in self.observers:
                return
            self._pending_libraries.add(library_id)
            self._debounce_deadline = max(self._debounce_deadline or 0.0, internal_ms().value / 1000 + delay_seconds)
            self._lock.notify()
