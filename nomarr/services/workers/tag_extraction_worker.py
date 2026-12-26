"""Tag extraction worker thread.

Single background threading.Thread that reads audio tags for files in the
``not_hydrated`` state and hydrates them in bounded batches with
``db.library.songs.hydrate_songs_batch``.  This is Pass 2 of the
two-pass scan pipeline:

  Pass 1 (scan): fast disk walk → upsert files → seed initial state edges
  Pass 2 (this): claim a song → read its audio tags → build one
                 ``HydrateSongInput`` → hold it in the batch in hand;
                 the batch is hydrated atomically (tags, relationships,
                 duration, not_hydrated → hydrated in one transaction)

  Files are claimed through the shared worker-claim mechanism so multiple
  extraction workers cannot process the same song concurrently.  The claims
  of the batch in hand are held until the batch is written, then released
  together.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import (
    transition_song_state,
)
from nomarr.components.workers.worker_discovery_comp import release_claim, release_claims_for_worker
from nomarr.components.workers.worker_tag_comp import discover_and_claim_file_for_tags
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_NOT_ERRORED,
)
from nomarr.helpers.constants.worker_limits import (
    HYDRATION_DEFER_INITIAL_S,
    HYDRATION_DEFER_MAX_S,
    MAX_CONSECUTIVE_ERRORS,
    TAG_EXTRACTION_BACKOFF_INITIAL_S,
    TAG_EXTRACTION_BACKOFF_MAX_S,
    TAG_HYDRATION_BATCH_MAX_WAIT_S,
    TAG_HYDRATION_BATCH_SIZE,
)
from nomarr.helpers.exceptions import DatabaseStateError, LibraryOperationConflict
from nomarr.helpers.time_helper import internal_s

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from nomarr.components.conversion.format_policy_comp import FormatPolicy
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

IDLE_SLEEP_S = 1.0


def _extract_hydrate_input(db: Database, song: SongIdentity) -> HydrateSongInput:
    """Extract audio metadata for one song and build its hydration payload.

    Builds exactly one :class:`HydrateSongInput` from the extracted audio
    metadata: parsed entity tags, the forward-compatible (accepted-but-ignored)
    metadata-cache fields and the duration.  Nothing is written; the worker
    hydrates the payloads of a batch together (see :func:`_hydrate_batch`).

    Steps:
    1. Load track record and resolve absolute path
    2. Extract audio metadata (mutagen via extract_metadata)
    3. Derive entity tags (including the file's ISRC, as ``isrc``) and metadata-cache
       fields in the metadata components; nothing is read from the file's ``nom:`` tags
       except its conversion note, the song's source record where the database has none

    Args:
        db: Database instance
        song: Semantic locator identity of the song record

    Raises:
        Exception: Propagated to caller for error counting and state transition

    """
    from nomarr.components.infrastructure.path_comp import build_library_path_for_song
    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping
    from nomarr.components.metadata.metadata_cache_comp import compute_metadata_cache_fields
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput

    song_value = db.library.get_song(song)
    if song_value is None:
        raise ValueError("Song not found for locator")
    path: str = song_value.path

    library_path = build_library_path_for_song(path, song.library, db)
    if not library_path.is_valid():
        msg = f"Invalid library path: {library_path.reason}"
        raise ValueError(msg)

    metadata = extract_metadata(library_path)

    # Derive entity tags and forward-compatible metadata-cache fields in the
    # metadata components (never in persistence).
    entity_tags = extract_entity_tag_mapping(metadata)
    metadata_cache = compute_metadata_cache_fields(metadata)

    duration = metadata.get("duration")
    note = metadata.get("conversion_note")
    return HydrateSongInput(
        entity_tags=entity_tags,
        metadata_cache=metadata_cache,
        duration_seconds=float(duration) if duration is not None else None,
        conversion_source=note,
        reacquire_reason=_REASONS.of(db, note),
        read_stat=(song_value.file_size, song_value.modified_time),
    )


_POLICY_TTL_S = 10.0


class _ReacquireReasons:
    """Re-acquire reasons of conversion notes under the settings now.

    The settings are read from the database at most every ``_POLICY_TTL_S`` seconds: a scan of a cleared
    library reads one note per song, and saving the settings recomputes every song itself.
    """

    def __init__(self) -> None:
        self._read_at = 0.0
        self._policy: FormatPolicy | None = None
        self._read_from: Database | None = None

    def of(self, db: Database, note: str | None) -> str | None:
        """The reason for *note*; ``None`` for no note, a dismissed one, or settings that are not valid."""
        if note is None:
            return None
        from nomarr.components.conversion.format_policy_comp import reacquire_reason_of_label
        from nomarr.components.conversion.format_settings_comp import policy_from_database

        now = internal_s().value
        try:
            if self._policy is None or db is not self._read_from or now - self._read_at > _POLICY_TTL_S:
                self._policy, self._read_at, self._read_from = policy_from_database(db), now, db
        except ValueError:
            logger.warning(
                "The conversion settings are invalid; a conversion note is stored without a re-acquire reason"
            )
            return None
        return reacquire_reason_of_label(note, self._policy)


_REASONS = _ReacquireReasons()


def _hydrate_batch(
    db: Database,
    batch: Sequence[tuple[SongIdentity, HydrateSongInput]],
    failed: list[SongIdentity],
) -> int:
    """Hydrate a batch in one transaction; return how many songs were hydrated.

    The batch is one chunk of ``hydrate_songs_batch``: it commits whole or not at
    all.  When it does not commit (one bad song fails every song in it), each
    song is hydrated on its own with ``hydrate_song`` so that only the songs that
    still fail are put in *failed*; their neighbours are hydrated.

    Raises:
        LibraryOperationConflict: A lifecycle operation holds the library.  Nothing of
            the song being hydrated is written; songs already hydrated stay hydrated,
            songs that failed before the refusal are in *failed*.

    """
    try:
        committed = db.library.songs.hydrate_songs_batch(batch, chunk_size=len(batch))
    except LibraryOperationConflict:
        raise
    except Exception:
        logger.exception("Batch hydration failed; hydrating its songs one at a time")
        committed = 0
    if committed == len(batch):
        return committed
    hydrated = 0
    for song, hydrate_input in batch:
        try:
            db.library.songs.hydrate_song(song, hydrate_input)
        except LibraryOperationConflict:
            raise
        except Exception:
            logger.exception("Error hydrating %s", song.normalized_path)
            failed.append(song)
        else:
            hydrated += 1
    return hydrated


class TagExtractionWorker(threading.Thread):
    """Background thread that extracts audio tags for unprocessed library files.

    Claims files in the ``not_hydrated`` state one at a time, reads their audio
    metadata via mutagen, and hydrates the extracted payloads together with
    ``db.library.songs.hydrate_songs_batch``, which writes tags, entity edges,
    one-shot duration and the ``hydrated`` state of the whole batch in one
    transaction.

    The batch in hand is written at once when no more work is claimable, when it
    holds ``TAG_HYDRATION_BATCH_SIZE`` songs, when ``TAG_HYDRATION_BATCH_MAX_WAIT_S``
    has passed since its first song, and on stop or pause (a pause returns only
    after the batch is written), so a single new song never waits for a batch to
    fill.  If a batch cannot be written as a whole, its songs are hydrated one at a
    time and only the songs that still fail are marked errored.

    Args:
        db: Shared Database instance (same as the application's main db)
        worker_id: Stable identifier for claim ownership tracking
        stop_event: Optional external threading.Event for cooperative shutdown
        on_idle_after_hydration: Called once nothing is left to read after songs were hydrated, so work that
            a library refused while songs waited for their tags (an automatic tag write) can start

    """

    def __init__(
        self,
        db: Database,
        worker_id: str = "tag_extractor",
        stop_event: threading.Event | None = None,
        on_idle_after_hydration: Callable[[], object] | None = None,
    ) -> None:
        super().__init__(daemon=True, name=f"TagExtractor-{worker_id}")
        self._db = db
        self._on_idle_after_hydration = on_idle_after_hydration
        self._hydrated_since_idle = False
        self._worker_id = worker_id
        self._stop_event = stop_event or threading.Event()
        self._pause_requested = threading.Event()
        self._paused = threading.Event()
        # The batch in hand: extracted songs whose claims this worker holds until they are written.
        self._batch: list[tuple[SongIdentity, HydrateSongInput]] = []
        self._batch_started: float | None = None  # monotonic time the first song joined the batch
        self._consecutive_errors = 0
        self._deferral_started: float | None = None  # monotonic time of the first refusal of this deferral period
        self._defer_wait_s = HYDRATION_DEFER_INITIAL_S
        self._backoff_s = TAG_EXTRACTION_BACKOFF_INITIAL_S
        self._claims_may_be_held = False  # a failed release leaves claims that only this worker can free

    def stop(self) -> None:
        """Signal the worker to write the batch in hand and stop."""
        self._stop_event.set()

    def pause(self, timeout: float) -> bool:
        """Stop claiming files and wait until the batch in hand is written; False if it is not in *timeout* s."""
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

    def _extract_into_batch(self, song: SongIdentity) -> None:
        """Extract one claimed song into the batch; an extraction error costs only this song."""
        claimed_at = internal_s().value  # the first song's wait counts from its claim, not the end of its read
        try:
            hydrate_input = _extract_hydrate_input(self._db, song)
        except Exception as exc:
            logger.exception("[%s] Error extracting tags", self._worker_id)
            outage = self._is_outage(song, exc)
            if not outage:
                self._mark_errored([song])
                self._consecutive_errors += 1
            try:
                release_claim(self._db, song, self._worker_id)
            except Exception:
                self._claims_may_be_held = True
                logger.exception("[%s] Failed to release claim", self._worker_id)
            if outage:
                self._back_off("the database or the library folder is unavailable")
            return
        if not self._batch:
            self._batch_started = claimed_at
        self._batch.append((song, hydrate_input))

    def _is_outage(self, song: SongIdentity, exc: Exception) -> bool:
        """True when *exc* comes from the database or an unavailable library folder, not from the song's file."""
        if isinstance(exc, DatabaseStateError):
            return True
        if not isinstance(exc, OSError):
            return False
        try:
            from nomarr.components.infrastructure.path_comp import any_library_folder_unavailable

            song_value = self._db.library.get_song(song)
            return song_value is not None and any_library_folder_unavailable([song_value.path], self._db)
        except Exception:
            logger.exception("[%s] Could not tell whether the library folder is available", self._worker_id)
            return True

    def _back_off(self, reason: str) -> None:
        """Wait before trying again, doubling the wait up to a maximum; the thread itself keeps running."""
        logger.warning("[%s] Waiting %.0f s before trying again: %s", self._worker_id, self._backoff_s, reason)
        self._wait_unless_interrupted(self._backoff_s)
        self._backoff_s = min(self._backoff_s * 2, TAG_EXTRACTION_BACKOFF_MAX_S)

    def _mark_errored(self, songs: list[SongIdentity]) -> None:
        try:
            transition_song_state(self._db, songs, STATE_NOT_ERRORED, STATE_ERRORED)
        except Exception:
            logger.exception("[%s] Failed to set error state", self._worker_id)

    def _batch_is_due(self) -> bool:
        """True when the batch is full or its first song has waited the longest allowed time."""
        if not self._batch or self._batch_started is None:
            return False
        # During a lifecycle deferral one song probes whether hydration is admitted again, so a
        # refusal does not throw away a whole batch of extraction work every back-off period.
        limit = 1 if self._deferral_started is not None else TAG_HYDRATION_BATCH_SIZE
        waited = internal_s().value - self._batch_started
        return len(self._batch) >= limit or waited >= TAG_HYDRATION_BATCH_MAX_WAIT_S

    def _flush_batch(self) -> None:
        """Write the batch in hand and release its claims; back off if a lifecycle operation refused it."""
        batch, self._batch, self._batch_started = self._batch, [], None
        if not batch:
            return
        failed: list[SongIdentity] = []
        deferred = False
        try:
            hydrated = _hydrate_batch(self._db, batch, failed)
            if hydrated:
                self._hydrated_since_idle = True
                self._consecutive_errors = 0
                self._backoff_s = TAG_EXTRACTION_BACKOFF_INITIAL_S
                if self._deferral_started is not None:
                    logger.info(
                        "[%s] Hydration resumed after %.0f s deferred by a lifecycle operation",
                        self._worker_id,
                        internal_s().value - self._deferral_started,
                    )
                    self._deferral_started = None
                    self._defer_wait_s = HYDRATION_DEFER_INITIAL_S
                logger.debug("[%s] Hydrated %d song(s)", self._worker_id, hydrated)
        except LibraryOperationConflict as conflict:
            # A library lifecycle operation (a tag write) holds the library: back off
            # instead of claiming the next file at once, and say so once per period.
            if self._deferral_started is None:
                self._deferral_started = internal_s().value
                logger.info(
                    "[%s] Hydration deferred by lifecycle conflict (%s); waiting up to %.0f s between attempts",
                    self._worker_id,
                    conflict,
                    HYDRATION_DEFER_MAX_S,
                )
            deferred = True
        finally:
            if failed:
                self._mark_errored(failed)
                self._consecutive_errors += len(failed)
            try:
                # The worker holds exactly the claims of this batch, so one statement frees them all.
                release_claims_for_worker(self._db, self._worker_id)
            except Exception:
                self._claims_may_be_held = True
                logger.exception("[%s] Failed to release claims", self._worker_id)
        if deferred:
            # Wait after releasing the claims, so the files are not held while we back off.
            self._wait_unless_interrupted(self._defer_wait_s)
            self._defer_wait_s = min(self._defer_wait_s * 2, HYDRATION_DEFER_MAX_S)

    def _free_leftover_claims(self) -> None:
        """Give back claims a failed release left behind; they would keep their songs from every worker."""
        if not self._claims_may_be_held:
            return
        release_claims_for_worker(self._db, self._worker_id)
        self._claims_may_be_held = False

    def _announce_idle(self) -> None:
        """Tell the owner that every song is read, once per stretch of hydration, unless a refusal is pending."""
        if not self._hydrated_since_idle or self._batch or self._deferral_started is not None:
            return
        self._hydrated_since_idle = False
        if self._on_idle_after_hydration is None:
            return
        try:
            self._on_idle_after_hydration()
        except Exception:
            logger.exception("[%s] The step after hydration failed", self._worker_id)

    def run(self) -> None:
        """Worker main loop: claim → extract into the batch → write the batch, repeat."""
        logger.info("[%s] Tag extraction worker started", self._worker_id)
        try:
            self._run_loop()
        finally:
            # Stop, error limit or an unexpected failure: the batch in hand is written (or its
            # claims released) before the thread ends.
            try:
                self._flush_batch()
            except Exception:
                logger.exception("[%s] Failed to write the last batch", self._worker_id)
        logger.info("[%s] Tag extraction worker stopped", self._worker_id)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            if self._pause_requested.is_set():
                try:
                    self._flush_batch()  # a pause is acknowledged only once the batch in hand is written
                except Exception:
                    logger.exception("[%s] Failed to write the batch before pausing", self._worker_id)
                self._paused.set()
                self._stop_event.wait(IDLE_SLEEP_S)
                continue
            self._paused.clear()
            try:
                self._step()
            except Exception:
                # A database outage must not end the thread: nothing restarts it, and no song would be
                # hydrated again until the container restarts.
                logger.exception("[%s] Tag extraction step failed", self._worker_id)
                self._back_off("the step failed")

    def _step(self) -> None:
        """Claim and extract one song, or write the batch in hand when nothing is claimable."""
        self._free_leftover_claims()
        song = discover_and_claim_file_for_tags(self._db, self._worker_id)
        if song is None:
            self._flush_batch()  # nothing more to claim: do not hold a partial batch back
            self._announce_idle()
            self._stop_event.wait(IDLE_SLEEP_S)
        else:
            self._extract_into_batch(song)
            if self._batch_is_due() or self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                self._flush_batch()
        if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            # Many songs in a row failing points at the environment more than at the songs; keep going,
            # but slowly, so a short mount or database fault does not end hydration for good.
            self._consecutive_errors = 0
            self._back_off(f"{MAX_CONSECUTIVE_ERRORS} songs failed in a row")
