"""Tag extraction worker thread.

Single background threading.Thread that reads audio tags for files in the
``not_hydrated`` state and submits them to the atomic song-hydration
intent (``db.library.songs.hydrate_song``).  This is Pass 2 of the
two-pass scan pipeline:

  Pass 1 (scan): fast disk walk → upsert files → seed initial state edges
  Pass 2 (this): read audio tags → build one ``HydrateSongInput`` →
                 hydrate atomically (tags, relationships, duration,
                 not_hydrated → hydrated in one unit of work)

  Files are claimed through the shared worker-claim mechanism so multiple
  extraction workers cannot process the same song concurrently.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import (
    transition_song_state,
)
from nomarr.components.workers.worker_discovery_comp import release_claim
from nomarr.components.workers.worker_tag_comp import discover_and_claim_file_for_tags
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_NOT_ERRORED,
)
from nomarr.helpers.constants.worker_limits import (
    HYDRATION_DEFER_INITIAL_S,
    HYDRATION_DEFER_MAX_S,
    MAX_CONSECUTIVE_ERRORS,
)
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.time_helper import internal_s

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

IDLE_SLEEP_S = 1.0


def _process_file(db: Database, song: SongIdentity) -> None:
    """Extract tags for one song and hydrate it via the atomic intent.

    Builds exactly one :class:`HydrateSongInput` from the extracted audio
    metadata and submits it to ``db.library.songs.hydrate_song``, which
    owns the whole unit of work: parsed ``nom:`` tags, entity relationships,
    the forward-compatible (accepted-but-ignored) metadata-cache fields,
    the one-shot duration fill, and the ``not_hydrated`` → ``hydrated``
    state transition are committed together (or rolled back together on
    failure).

    Steps:
    1. Load track record and resolve absolute path
    2. Extract audio metadata (mutagen via extract_metadata)
    3. Derive entity tags (including the file's ISRC, as ``isrc``) and metadata-cache
       fields in the metadata components; nothing is read from the file's ``nom:`` tags
    4. Submit one HydrateSongInput to the atomic hydration intent

    Args:
        db: Database instance
        song: Semantic locator identity of the song record

    Raises:
        Exception: Propagated to caller for error counting and state transition

    """
    from nomarr.components.infrastructure.path_comp import build_library_path_from_input
    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping
    from nomarr.components.metadata.metadata_cache_comp import compute_metadata_cache_fields
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput

    song_value = db.library.get_song(song)
    if song_value is None:
        raise ValueError("Song not found for locator")
    path: str = song_value.path

    library_path = build_library_path_from_input(path, db)
    if not library_path.is_valid():
        msg = f"Invalid library path: {library_path.reason}"
        raise ValueError(msg)

    metadata = extract_metadata(library_path)

    # Derive entity tags and forward-compatible metadata-cache fields in the
    # metadata components (never in persistence).
    entity_tags = extract_entity_tag_mapping(metadata)
    metadata_cache = compute_metadata_cache_fields(metadata)

    # One atomic single-song hydration intent (tags, relationships, cache
    # fields, one-shot duration, state transition all in one unit of work).
    duration = metadata.get("duration")
    hydrate_input = HydrateSongInput(
        entity_tags=entity_tags,
        metadata_cache=metadata_cache,
        duration_seconds=float(duration) if duration is not None else None,
    )
    db.library.songs.hydrate_song(song, hydrate_input)


class TagExtractionWorker(threading.Thread):
    """Background thread that extracts audio tags for unprocessed library files.

    Claims files in the ``not_hydrated`` state, reads their audio metadata
    via mutagen, and submits one ``HydrateSongInput`` to the atomic
    ``db.library.songs.hydrate_song`` intent, which writes tags, entity
    edges, one-shot duration, and the ``hydrated`` state in one unit of work.

    Args:
        db: Shared Database instance (same as the application's main db)
        worker_id: Stable identifier for claim ownership tracking
        stop_event: Optional external threading.Event for cooperative shutdown

    """

    def __init__(
        self,
        db: Database,
        worker_id: str = "tag_extractor",
        stop_event: threading.Event | None = None,
    ) -> None:
        super().__init__(daemon=True, name=f"TagExtractor-{worker_id}")
        self._db = db
        self._worker_id = worker_id
        self._stop_event = stop_event or threading.Event()
        self._pause_requested = threading.Event()
        self._paused = threading.Event()

    def stop(self) -> None:
        """Signal the worker to stop after its current file completes."""
        self._stop_event.set()

    def pause(self, timeout: float) -> bool:
        """Stop claiming files and wait until the file in hand is done; False if it is not done in *timeout* s."""
        self._pause_requested.set()
        if not self.is_alive():
            return True
        return self._paused.wait(timeout)

    def resume(self) -> None:
        """Go back to claiming files after :meth:`pause`."""
        self._pause_requested.clear()

    def _wait_unless_interrupted(self, seconds: float) -> None:
        """Sleep up to *seconds* in short slices, returning early on stop or a pause request."""
        deadline = internal_s().value + seconds
        while not self._stop_event.is_set() and not self._pause_requested.is_set():
            remaining = deadline - internal_s().value
            if remaining <= 0:
                return
            self._stop_event.wait(min(IDLE_SLEEP_S, remaining))

    def run(self) -> None:
        """Worker main loop: discover → process, repeat."""
        logger.info("[%s] Tag extraction worker started", self._worker_id)
        consecutive_errors = 0
        deferral_started: float | None = None  # monotonic time of the first refusal of this deferral period
        defer_wait_s = HYDRATION_DEFER_INITIAL_S

        while not self._stop_event.is_set():
            if self._pause_requested.is_set():
                self._paused.set()
                self._stop_event.wait(IDLE_SLEEP_S)
                continue
            self._paused.clear()
            song = discover_and_claim_file_for_tags(self._db, self._worker_id)
            if song is None:
                self._stop_event.wait(IDLE_SLEEP_S)
                continue
            deferred = False
            try:
                _process_file(self._db, song)
                consecutive_errors = 0
                if deferral_started is not None:
                    logger.info(
                        "[%s] Hydration resumed after %.0f s deferred by a lifecycle operation",
                        self._worker_id,
                        internal_s().value - deferral_started,
                    )
                    deferral_started = None
                    defer_wait_s = HYDRATION_DEFER_INITIAL_S
                logger.debug("[%s] Extracted tags", self._worker_id)
            except LibraryOperationConflict as conflict:
                # A library lifecycle operation (a tag write) holds the library: back off
                # instead of claiming the next file at once, and say so once per period.
                if deferral_started is None:
                    deferral_started = internal_s().value
                    logger.info(
                        "[%s] Hydration deferred by lifecycle conflict (%s); waiting up to %.0f s between attempts",
                        self._worker_id,
                        conflict,
                        HYDRATION_DEFER_MAX_S,
                    )
                deferred = True
            except Exception:
                logger.exception("[%s] Error extracting tags", self._worker_id)
                try:
                    transition_song_state(self._db, [song], STATE_NOT_ERRORED, STATE_ERRORED)
                except Exception:
                    logger.exception("[%s] Failed to set error state", self._worker_id)
                consecutive_errors += 1
                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    logger.error(
                        "[%s] %d consecutive errors — stopping tag extraction worker",
                        self._worker_id,
                        consecutive_errors,
                    )
                    break
            finally:
                try:
                    release_claim(self._db, song, self._worker_id)
                except Exception:
                    logger.exception("[%s] Failed to release claim", self._worker_id)
            if deferred:
                # Wait after releasing the claim, so the file is not held while we back off.
                self._wait_unless_interrupted(defer_wait_s)
                defer_wait_s = min(defer_wait_s * 2, HYDRATION_DEFER_MAX_S)

        logger.info("[%s] Tag extraction worker stopped", self._worker_id)
