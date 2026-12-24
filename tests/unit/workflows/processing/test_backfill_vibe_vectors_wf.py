"""The backfill workflow: which songs it takes, what each outcome means, how it stops, and when it gives up."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError
from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_DECODED_AHEAD,
    VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
from nomarr.helpers.exceptions import DuplicateEntityError
from nomarr.helpers.time_helper import internal_s
from nomarr.workflows.processing import backfill_vibe_vectors_wf as wf
from nomarr.workflows.processing.backfill_vibe_vectors_wf import (
    LibraryUnavailableError,
    VibeModelFailedError,
    VibeOutcome,
    backfill_vibe_vectors_workflow,
)

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
MODEL = SimpleNamespace(tag="vibe:t")
AUDIO = np.ones(8, dtype=np.float32)


def _item(n: int) -> SongToEmbed:
    return SongToEmbed(song=SongIdentity(library=LIB, normalized_path=f"{n}.flac"), path=f"/m/{n}.flac")


class _Library:
    """The database as the workflow sees it: songs without a vector, listed in order, leaving when a vector is stored."""

    def __init__(self, count: int) -> None:
        self.pending = [_item(n) for n in range(count)]
        self.db = MagicMock()
        self.db.ml.list_songs_missing_vector.side_effect = self._list
        self.db.ml.replace_song_backbone_vector.side_effect = self._store
        self.listed_limits: list[int] = []
        self.stored: list[str] = []
        self.store_error: dict[str, Exception] = {}

    def _list(self, _backbone: str, _tag: str, limit: int) -> list[SongToEmbed]:
        self.listed_limits.append(limit)
        return list(self.pending)[:limit]

    def _store(self, song: SongIdentity, _backbone: str, _command: object) -> None:
        path = f"/m/{song.normalized_path}"
        if path in self.store_error:
            if isinstance(self.store_error[path], DuplicateEntityError):
                self.pending[:] = [p for p in self.pending if p.song != song]  # the other writer's vector is there
            raise self.store_error[path]
        self.pending[:] = [p for p in self.pending if p.song != song]
        self.stored.append(path)


class _Run:
    """Calls the workflow with the decoder, path check and embedding replaced; records what it reports."""

    def __init__(self, library: _Library) -> None:
        self.library = library
        self.reports: list[tuple[VibeOutcome, str]] = []
        self.decoded: list[str] = []
        self.sent_to_decode = 0  # songs whose decode was submitted
        self.waveform = AUDIO
        self.unreadable: set[str] = set()  # decoding these raises the decoder's crash error
        self.invalid: set[str] = set()  # library paths that cannot be built
        self.unavailable: Any = lambda _paths: False  # the library folder probe, asked for each unreadable song
        self.decode: Any = None  # replace to slow or block a decode
        self.embed: Any = lambda _m, wave, _p: SimpleNamespace(vector=(1.0,)) if wave.size else None

    def _decode(self, path: Any, target_sr: int) -> Any:
        self.decoded.append(path.absolute)
        if self.decode is not None:
            self.decode(path.absolute)
        if path.absolute in self.unreadable:
            raise AudioLoadCrashError("cannot decode")
        return SimpleNamespace(waveform=self.waveform)

    def go(self, *, skip: Any = (), should_stop: Any = lambda: False, threads: int = 2) -> None:
        def build(stored_path: str, **_k: Any) -> Any:
            self.sent_to_decode += 1
            return SimpleNamespace(is_valid=lambda: stored_path not in self.invalid, absolute=stored_path)

        with (
            patch.object(wf, "build_library_path_from_db", side_effect=build),
            patch.object(wf, "load_audio_mono", side_effect=self._decode),
            patch.object(wf, "any_library_folder_unavailable", side_effect=lambda paths, _db: self.unavailable(paths)),
            patch.object(wf, "embed_song_vibe", side_effect=lambda m, w, p: self.embed(m, w, p)),
        ):
            backfill_vibe_vectors_workflow(
                self.library.db,
                MODEL,  # type: ignore[arg-type]
                skip=skip,
                should_stop=should_stop,
                report=lambda outcome, path: self.reports.append((outcome, path)),
                decode_threads=threads,
            )

    def outcomes(self) -> dict[str, VibeOutcome]:
        return {path: outcome for outcome, path in self.reports}


@pytest.mark.spec("20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-")
@pytest.mark.proves("Songs without a current one get it from a background run that Nomarr starts on its own")
@pytest.mark.unit
def test_every_song_without_a_vector_is_made_stored_and_reported_once() -> None:
    """Twelve songs, a batch of five: all get a vector and are reported once each, as made."""
    run = _Run(_Library(12))
    with patch.object(wf, "VIBE_BACKFILL_BATCH", 5):
        run.go()
    assert sorted(run.library.stored) == sorted(f"/m/{n}.flac" for n in range(12))
    assert len(run.reports) == 12
    assert set(run.outcomes().values()) == {VibeOutcome.MADE}
    assert run.library.pending == []


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("Only a file that itself cannot be read or decoded counts against its song.")
@pytest.mark.unit
def test_an_unreadable_file_and_an_invalid_path_are_reported_unreadable_and_not_tried_again() -> None:
    """A file the decoder cannot read and a path that cannot be built are both unreadable; neither is listed again."""
    run = _Run(_Library(4))
    run.unreadable.add("/m/1.flac")
    run.invalid.add("/m/2.flac")
    run.go()
    assert run.outcomes()["/m/1.flac"] is VibeOutcome.UNREADABLE
    assert run.outcomes()["/m/2.flac"] is VibeOutcome.UNREADABLE
    assert run.decoded.count("/m/1.flac") == 1
    assert "/m/2.flac" not in run.decoded  # nothing to decode
    assert len(run.reports) == 4


@pytest.mark.spec("20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded")
@pytest.mark.proves("holds at most one batch of songs in memory at a time")
@pytest.mark.unit
def test_no_more_than_the_decode_threads_plus_the_decoded_ahead_songs_are_held_at_a_time() -> None:
    """Waveforms are 27 MB to 1 GB each: songs decoded or being decoded and not yet embedded stay within the bound."""
    run = _Run(_Library(30))
    started = [0]
    embedded = [0]
    most = [0]
    lock = threading.Lock()

    def decode(_path: str) -> None:
        with lock:
            started[0] += 1
            most[0] = max(most[0], started[0] - embedded[0])
        time.sleep(0.002)

    def embed(_m: Any, wave: Any, _p: str) -> Any:
        with lock:
            embedded[0] += 1
        return SimpleNamespace(vector=(1.0,))

    run.decode, run.embed = decode, embed
    run.go(threads=3)
    assert embedded[0] == 30
    assert most[0] <= 3 + VIBE_BACKFILL_DECODED_AHEAD


@pytest.mark.spec("20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-")
@pytest.mark.proves("can be stopped and continued there")
@pytest.mark.unit
def test_a_stop_starts_no_decode_cancels_the_queued_ones_and_does_not_wait_for_the_running_one() -> None:
    """One decode is stuck on a long file: the workflow still returns at once, and the songs queued behind it never start."""
    run = _Run(_Library(10))
    entered, release = threading.Event(), threading.Event()

    def decode(_path: str) -> None:
        entered.set()
        release.wait(30)

    run.decode = decode
    began = internal_s().value
    # The decoder stays replaced after the run returns, so a queued decode that was not cancelled shows itself.
    with patch.object(wf, "load_audio_mono", side_effect=run._decode):
        # Stop only once the queue behind the stuck decode is full, so there is something to cancel.
        run.go(
            should_stop=lambda: entered.is_set() and run.sent_to_decode >= 1 + VIBE_BACKFILL_DECODED_AHEAD, threads=1
        )
        elapsed = internal_s().value - began
        release.set()
        time.sleep(0.2)  # a queued decode that was not cancelled would start now
    assert elapsed < 5
    assert run.decoded == ["/m/0.flac"]
    assert run.reports == []


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("the work waits or its run ends as failed, and the songs in hand are left as they were")
@pytest.mark.unit
def test_a_decoder_error_that_is_not_about_the_file_ends_the_run() -> None:
    """Out of memory or a bug in the decoder is not a corrupt file."""
    run = _Run(_Library(2))

    def decode(_path: str) -> None:
        raise MemoryError

    run.decode = decode
    with pytest.raises(MemoryError):
        run.go()


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("the database, the GPU or a model fails, the work waits or its run ends as failed")
@pytest.mark.unit
def test_a_model_that_fails_on_song_after_song_ends_the_run_as_failed() -> None:
    """embed_song_vibe swallows the model's error per song; several in a row mean the model, not the songs."""
    run = _Run(_Library(20))
    run.embed = lambda _m, _w, _p: None  # the model fails and the wrapper returns None
    with pytest.raises(VibeModelFailedError, match="in a row"):
        run.go()
    assert len(run.reports) == VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW
    assert len(run.library.stored) == 0


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("the work waits or its run ends as failed, and the songs in hand are left as they were")
@pytest.mark.unit
def test_songs_of_an_unavailable_library_are_left_alone_and_the_other_libraries_are_still_made() -> None:
    """Song 0 sits in an unmounted library: songs 1-3 are made, song 0 is not reported, and the run counts as failed.

    A run that ended well would be started again at once for song 0; a failed one waits for the retry policy.
    """
    run = _Run(_Library(4))
    run.unreadable.add("/m/0.flac")
    run.unavailable = lambda paths: "/m/0.flac" in paths
    with pytest.raises(LibraryUnavailableError, match="not available for 1 song;"):
        run.go(threads=1)
    assert sorted(run.library.stored) == [f"/m/{n}.flac" for n in (1, 2, 3)]
    assert "/m/0.flac" not in run.outcomes()
    assert run.decoded.count("/m/0.flac") == 1  # skipped for the rest of the run, not retried
