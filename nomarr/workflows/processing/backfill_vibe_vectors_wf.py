"""Makes the vibe vector of every analysed song that lacks a current one.

Decoding a song costs about 0.7 CPU-seconds and embedding it on a GPU about 0.06 s, so a small pool of
threads decodes ahead while the calling thread embeds and stores. The decoder releases the GIL, so the
threads really run side by side.

Results are taken in the order the decodes finish, not the order they were started: one long mix must not
keep the model idle while the songs behind it are ready. At most ``decode_threads +
VIBE_BACKFILL_DECODED_AHEAD`` songs are decoded or being decoded at any moment, because a song of 3.5
minutes is about 27 MB of audio and a long mix up to 1 GB.
"""

from __future__ import annotations

import logging
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from enum import Enum
from typing import TYPE_CHECKING

from nomarr.components.infrastructure.path_comp import any_library_folder_unavailable, build_library_path_from_db
from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError, load_audio_mono
from nomarr.components.ml.resources.ml_worker_context_comp import set_current_song
from nomarr.components.ml.text_search.ml_vibe_embed_comp import embed_song_vibe
from nomarr.helpers.constants.text_search import (
    VIBE_BACKBONE,
    VIBE_BACKFILL_BATCH,
    VIBE_BACKFILL_DECODED_AHEAD,
    VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW,
    VIBE_BACKFILL_POLL_SECONDS,
    VIBE_SAMPLE_RATE,
)
from nomarr.helpers.exceptions import DuplicateEntityError, EntityNotFoundError, ReferentialIntegrityError

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

    import numpy as np

    from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel
    from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


class VibeOutcome(Enum):
    """What became of one song."""

    MADE = "made"  # the song has its vector (written here, or by a worker at the same moment)
    UNREADABLE = "unreadable"  # its file could not be read, or has no audio, or the model made nothing of it
    GONE = "gone"  # the song was deleted or moved during the run


class VibeModelFailedError(RuntimeError):
    """The model made no vector for several songs with audio in a row: it is broken, not those songs."""


class LibraryUnavailableError(RuntimeError):
    """A song could not be read and its library folder is gone, unlistable or empty (an unmounted disk)."""


def backfill_vibe_vectors_workflow(
    db: Database,
    model: VibeAudioModel,
    *,
    skip: Collection[str],
    should_stop: Callable[[], bool],
    report: Callable[[VibeOutcome, str], None],
    decode_threads: int,
) -> None:
    """Make the vibe vector of every song that lacks one, until none is left or *should_stop* says so.

    Songs stored at a path in *skip* are left alone (the caller already found them unreadable or gone).
    Every song is reported once through *report* with its stored path. A stop is answered after the song in
    hand; decodes still running are not waited for.

    Raises:
        LibraryUnavailableError: songs were left without a vector because their library folder is unavailable. Raised
            at the end, after the songs of the other libraries were made; the songs left alone are never reported, so
            the caller does not remember them as unreadable.
        VibeModelFailedError: the model made nothing of ``VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW`` songs with audio
            in a row.
        Exception: anything else that is not about one song (a lost database, for one) is not caught.

    """
    _Run(db, model, set(skip), should_stop, report, decode_threads).run()


def _decode(path: LibraryPath) -> np.ndarray | None:
    """The song's mono waveform at the vibe model's rate, or ``None`` when the file cannot be read."""
    try:
        waveform: np.ndarray = load_audio_mono(path, target_sr=VIBE_SAMPLE_RATE).waveform
    except AudioLoadCrashError, ValueError:
        return None
    return waveform


class _Run:
    """One call of the workflow: the songs listed, being decoded, and skipped."""

    def __init__(
        self,
        db: Database,
        model: VibeAudioModel,
        skip: set[str],
        should_stop: Callable[[], bool],
        report: Callable[[VibeOutcome, str], None],
        decode_threads: int,
    ) -> None:
        self._db = db
        self._model = model
        self._skip = skip
        self._should_stop = should_stop
        self._report = report
        self._capacity = decode_threads + VIBE_BACKFILL_DECODED_AHEAD
        self._pool = ThreadPoolExecutor(max_workers=decode_threads, thread_name_prefix="vibe-decode")
        self._listed: deque[SongToEmbed] = deque()  # listed, not yet sent to a decode
        self._in_flight: dict[Future[np.ndarray | None], SongToEmbed] = {}
        self._exhausted = False  # the database has no more songs to offer
        self._model_failures = 0  # songs with audio in a row that the model made nothing of
        self._unavailable = 0  # songs left alone because their library folder is unavailable

    def run(self) -> None:
        try:
            while not self._should_stop():
                self._start_decodes()
                if not self._in_flight:
                    if self._unavailable and not self._should_stop():
                        # A failure even when other songs were made: those left alone still lack a vector, and a run
                        # that ended well would be started again at once, over and over, instead of after a wait.
                        msg = (
                            f"The music library is not available for {self._unavailable} song{'s' if self._unavailable > 1 else ''}; "
                            "check that its folder is there and mounted."
                        )
                        raise LibraryUnavailableError(msg)
                    return
                done, _ = futures_wait(self._in_flight, timeout=VIBE_BACKFILL_POLL_SECONDS, return_when=FIRST_COMPLETED)
                while done:
                    future = done.pop()  # one at a time: the others' waveforms are not held by this set
                    self._finish(self._in_flight.pop(future), future)
                    del future
                    if self._should_stop():
                        return
        finally:
            # Running decodes cannot be interrupted and are not waited for; the queued ones never start.
            self._pool.shutdown(wait=False, cancel_futures=True)

    def _start_decodes(self) -> None:
        while len(self._in_flight) < self._capacity and not self._should_stop():
            item = self._next_song()
            if item is None:
                return
            library_path = build_library_path_from_db(stored_path=item.path, db=self._db, library_id=None)
            if not library_path.is_valid():
                self._settle(item, VibeOutcome.UNREADABLE)
                continue
            self._in_flight[self._pool.submit(_decode, library_path)] = item

    def _next_song(self) -> SongToEmbed | None:
        """The next listed song; the database is read again when the list is used up."""
        if not self._listed and not self._exhausted:
            in_flight = {item.path for item in self._in_flight.values()}
            batch = self._db.ml.list_songs_missing_vector(
                VIBE_BACKBONE, self._model.tag, VIBE_BACKFILL_BATCH + len(self._skip) + len(in_flight)
            )
            # A song being decoded still lacks its vector: it must not be listed and decoded again.
            self._listed.extend(
                [item for item in batch if item.path not in self._skip and item.path not in in_flight][
                    :VIBE_BACKFILL_BATCH
                ]
            )
            self._exhausted = not self._listed
        return self._listed.popleft() if self._listed else None

    def _finish(self, item: SongToEmbed, future: Future[np.ndarray | None]) -> None:
        waveform = future.result()  # an error that is not about this file ends the run
        if waveform is None:
            self._settle(item, VibeOutcome.UNREADABLE)
        else:
            self._settle(item, self._embed_and_store(item, waveform))

    def _embed_and_store(self, item: SongToEmbed, waveform: np.ndarray) -> VibeOutcome:
        set_current_song(item.path)
        command = embed_song_vibe(self._model, waveform, item.path)
        if command is None:
            if waveform.size == 0:
                return VibeOutcome.UNREADABLE  # no audio in the file
            # embed_song_vibe logs a model error and returns None. Many of those in a row are the model's fault.
            self._model_failures += 1
            if self._model_failures >= VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW:
                self._settle(item, VibeOutcome.UNREADABLE)
                msg = f"The vibe model could not embed {self._model_failures} songs in a row; it is probably broken."
                raise VibeModelFailedError(msg)
            return VibeOutcome.UNREADABLE
        self._model_failures = 0
        try:
            self._db.ml.replace_song_backbone_vector(item.song, VIBE_BACKBONE, command)
        except EntityNotFoundError, ReferentialIntegrityError:
            return VibeOutcome.GONE  # deleted or moved during the run; a lost connection is not caught here
        except DuplicateEntityError:
            return VibeOutcome.MADE  # a worker wrote this song's vector at the same moment: it has one
        return VibeOutcome.MADE

    def _settle(self, item: SongToEmbed, outcome: VibeOutcome) -> None:
        if outcome is VibeOutcome.UNREADABLE and any_library_folder_unavailable([item.path], self._db):
            # Asked for each unreadable song (they are rare). A missing, unlistable or empty library root makes its
            # songs unreadable through no fault of theirs, but it must not stop the songs of the other libraries:
            # leave the song alone for this run and report nothing about it.
            self._skip.add(item.path)
            self._unavailable += 1
            return
        if outcome is not VibeOutcome.MADE:
            self._skip.add(item.path)
        self._report(outcome, item.path)
