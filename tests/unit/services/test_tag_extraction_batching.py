"""The tag extraction worker hydrates the songs it extracted together, in bounded batches.

The worker reads the audio metadata of each claimed song on its own and hands the payloads
to ``db.library.songs.hydrate_songs_batch``. These tests drive ``TagExtractionWorker.run`` in
the calling thread with a scripted queue of claimable songs and a recording database.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.services.workers import tag_extraction_worker as module

pytestmark = [pytest.mark.unit, pytest.mark.mocked]


def _song(n: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="11111111-1111-1111-1111-111111111111"),
        normalized_path=f"track{n}.flac",
    )


@dataclass
class _Harness:
    """A worker whose claims, extraction and database writes are recorded in call order."""

    events: list[tuple[str, Any]] = field(default_factory=list)
    batch_fails: bool = False
    bad_songs: set[str] = field(default_factory=set)
    bad_extractions: set[str] = field(default_factory=set)
    conflict_on_batch: int = 0  # refuse this many batch writes with a lifecycle conflict
    worker: module.TagExtractionWorker | None = None

    def build(self, monkeypatch: pytest.MonkeyPatch, songs: list[SongIdentity]) -> module.TagExtractionWorker:
        queue = list(songs)
        stop = threading.Event()
        db = MagicMock()

        def hydrate_songs_batch(batch: Any, *, chunk_size: int) -> int:
            self.events.append(("batch", [s.normalized_path for s, _ in batch]))
            assert chunk_size == len(batch)  # the whole batch is one chunk, so one transaction
            if self.conflict_on_batch:
                self.conflict_on_batch -= 1
                raise LibraryOperationConflict("hydration", scan_state="scanned", tag_write_state="writing")
            if self.batch_fails or any(s.normalized_path in self.bad_songs for s, _ in batch):
                return 0  # the real method logs a failed chunk and reports it as not committed
            return len(batch)

        def hydrate_song(song: SongIdentity, _input: object) -> None:
            self.events.append(("single", song.normalized_path))
            if song.normalized_path in self.bad_songs:
                raise RuntimeError("bad song")

        def extract(_db: object, song: SongIdentity) -> object:
            if song.normalized_path in self.bad_extractions:
                raise ValueError("unreadable")
            return SimpleNamespace(path=song.normalized_path)

        db.library.songs.hydrate_songs_batch.side_effect = hydrate_songs_batch
        db.library.songs.hydrate_song.side_effect = hydrate_song
        monkeypatch.setattr(module, "discover_and_claim_file_for_tags", lambda _db, _w: queue.pop(0) if queue else None)
        monkeypatch.setattr(module, "_extract_hydrate_input", extract)
        monkeypatch.setattr(
            module,
            "transition_song_state",
            lambda _db, ss, _a, _b: self.events.append(("errored", [s.normalized_path for s in ss])),
        )
        monkeypatch.setattr(
            module, "release_claims_for_worker", lambda _db, _w: self.events.append(("release", None)) or 0
        )
        monkeypatch.setattr(
            module, "release_claim", lambda _db, s, _w: self.events.append(("release-one", s.normalized_path))
        )
        self.worker = module.TagExtractionWorker(db, stop_event=stop)
        # The idle wait is the end of the script: nothing more is claimable, so stop.
        monkeypatch.setattr(stop, "wait", lambda *_a: stop.set())
        monkeypatch.setattr(self.worker, "_wait_unless_interrupted", lambda _s: None)
        return self.worker

    def kinds(self, kind: str) -> list[Any]:
        return [payload for k, payload in self.events if k == kind]


@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
@pytest.mark.proves("One transaction per song is slow on a first scan")
def test_songs_are_hydrated_together_in_batches_not_one_transaction_each(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "TAG_HYDRATION_BATCH_SIZE", 3)
    h = _Harness()
    h.build(monkeypatch, [_song(n) for n in range(7)]).run()

    assert h.kinds("batch") == [
        ["track0.flac", "track1.flac", "track2.flac"],
        ["track3.flac", "track4.flac", "track5.flac"],
        ["track6.flac"],
    ]
    assert h.kinds("single") == []


@pytest.mark.spec("20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can")
@pytest.mark.proves("so a single new song never waits")
def test_a_single_new_song_is_written_at_once_when_nothing_else_is_claimable(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness()
    h.build(monkeypatch, [_song(1)]).run()

    assert h.kinds("batch") == [["track1.flac"]]  # the batch size (100) was never reached


@pytest.mark.spec("20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can")
@pytest.mark.proves("when it has waited long enough")
def test_a_batch_is_written_when_its_first_song_has_waited_the_maximum_time(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]
    monkeypatch.setattr(module, "internal_s", lambda: SimpleNamespace(value=clock[0]))
    h = _Harness()
    worker = h.build(monkeypatch, [_song(n) for n in range(4)])
    real_extract = module._extract_hydrate_input

    def slow_extract(db: object, song: SongIdentity) -> object:
        clock[0] += module.TAG_HYDRATION_BATCH_MAX_WAIT_S / 2  # each file takes half the allowance
        return real_extract(db, song)

    monkeypatch.setattr(module, "_extract_hydrate_input", slow_extract)
    worker.run()

    assert h.kinds("batch") == [["track0.flac", "track1.flac"], ["track2.flac", "track3.flac"]]


@pytest.mark.spec("20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can")
@pytest.mark.proves("A stop or a pause takes effect only after the batch in hand is written")
def test_a_pause_is_acknowledged_only_after_the_batch_in_hand_is_written(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness()
    worker = h.build(monkeypatch, [_song(1), _song(2)])
    real_extract = module._extract_hydrate_input

    def extract_then_pause(db: object, song: SongIdentity) -> object:
        worker._pause_requested.set()  # the pause arrives while the song is being read
        return real_extract(db, song)

    monkeypatch.setattr(module, "_extract_hydrate_input", extract_then_pause)
    paused_after: list[int] = []
    monkeypatch.setattr(worker._paused, "set", lambda: paused_after.append(len(h.kinds("batch"))))
    worker.run()

    assert paused_after[0] == 1  # the batch was already written when the pause was acknowledged
    assert h.kinds("batch") == [["track1.flac"]]  # and nothing more was claimed after it


@pytest.mark.spec("20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can")
@pytest.mark.proves("A stop or a pause takes effect only after the batch in hand is written")
def test_stopping_writes_the_batch_in_hand(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness()
    worker = h.build(monkeypatch, [_song(1), _song(2)])
    real_extract = module._extract_hydrate_input

    def extract_then_stop(db: object, song: SongIdentity) -> object:
        worker.stop()
        return real_extract(db, song)

    monkeypatch.setattr(module, "_extract_hydrate_input", extract_then_stop)
    worker.run()

    assert h.kinds("batch") == [["track1.flac"]]
    assert h.kinds("release") == [None]


@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
@pytest.mark.proves(
    "When a batch does not commit, its songs are written one at a time and only those that still fail are marked errored"
)
def test_a_failed_batch_is_retried_song_by_song_and_only_the_bad_song_is_errored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = _Harness(bad_songs={"track1.flac"})
    h.build(monkeypatch, [_song(0), _song(1), _song(2)]).run()

    assert h.kinds("single") == ["track0.flac", "track1.flac", "track2.flac"]
    assert h.kinds("errored") == [["track1.flac"]]
    assert h.worker is not None
    assert h.worker._consecutive_errors == 1  # the two neighbours hydrated; one error is counted


@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
@pytest.mark.proves("one bad song must not hold back its batch")
def test_an_extraction_error_costs_only_its_own_song(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness(bad_extractions={"track1.flac"})
    h.build(monkeypatch, [_song(0), _song(1), _song(2)]).run()

    assert h.kinds("errored") == [["track1.flac"]]
    assert h.kinds("release-one") == ["track1.flac"]  # the unreadable song's claim is not held for the batch
    assert h.kinds("batch") == [["track0.flac", "track2.flac"]]


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("background work waits and resumes")
def test_a_lifecycle_conflict_defers_the_whole_batch_without_errors_or_leaked_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = _Harness(conflict_on_batch=1)
    worker = h.build(monkeypatch, [_song(0), _song(1)])
    waits: list[float] = []
    monkeypatch.setattr(worker, "_wait_unless_interrupted", waits.append)
    worker.run()

    assert h.kinds("errored") == []
    assert h.kinds("single") == []  # a refusal is not a failed chunk: nothing is retried song by song
    assert h.kinds("batch") == [["track0.flac", "track1.flac"]]
    assert h.kinds("release") == [None]  # the claims of the refused batch are given back
    assert waits == [module.HYDRATION_DEFER_INITIAL_S]


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("background work waits and resumes")
def test_work_refused_while_songs_awaited_their_tags_is_started_once_they_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = _Harness()
    worker = h.build(monkeypatch, [_song(0), _song(1)])
    worker._on_idle_after_hydration = lambda: h.events.append(("idle", None))
    worker.run()

    assert h.kinds("batch") == [["track0.flac", "track1.flac"]]
    assert h.kinds("idle") == [None]  # once, after the last song was read and nothing was left to claim


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("background work waits and resumes")
def test_nothing_is_announced_while_a_refusal_still_holds_songs_back(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness(conflict_on_batch=1)
    worker = h.build(monkeypatch, [_song(0)])
    worker._on_idle_after_hydration = lambda: h.events.append(("idle", None))
    worker.run()

    assert h.kinds("idle") == []


@pytest.mark.spec("20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can")
@pytest.mark.proves("while writes are refused one song at a time is read as a probe")
def test_after_a_refusal_one_song_probes_before_a_full_batch_is_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness(conflict_on_batch=1)
    worker = h.build(monkeypatch, [_song(n) for n in range(5)])
    monkeypatch.setattr(module, "TAG_HYDRATION_BATCH_SIZE", 3)
    worker.run()

    # 3 songs refused, then one song alone is the probe that succeeds, then full batches again.
    assert h.kinds("batch") == [["track0.flac", "track1.flac", "track2.flac"], ["track3.flac"], ["track4.flac"]]


@pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
@pytest.mark.proves("A song is worked on by one background worker at a time")
def test_claims_are_released_only_after_the_batch_is_written(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness()
    h.build(monkeypatch, [_song(0), _song(1)]).run()

    names = [k for k, _ in h.events]
    assert names == ["batch", "release"]


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves(
    "When a library folder is unavailable, or the database, the GPU or a model fails, the work waits or its run ends as failed"
)
def test_a_database_error_while_claiming_does_not_end_the_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness()
    worker = h.build(monkeypatch, [_song(0)])
    real_claim = module.discover_and_claim_file_for_tags
    calls = [0]

    def claim(db: object, worker_id: str) -> object:
        calls[0] += 1
        if calls[0] == 1:
            raise RuntimeError("connection lost")
        return real_claim(db, worker_id)

    monkeypatch.setattr(module, "discover_and_claim_file_for_tags", claim)
    waits: list[float] = []
    monkeypatch.setattr(worker, "_wait_unless_interrupted", waits.append)
    worker.run()

    assert h.kinds("batch") == [["track0.flac"]]  # the song was hydrated after the outage
    assert waits == [module.TAG_EXTRACTION_BACKOFF_INITIAL_S]


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("Only a file that itself cannot be read or decoded counts against its song")
def test_an_unavailable_library_folder_does_not_mark_the_song_errored(monkeypatch: pytest.MonkeyPatch) -> None:
    h = _Harness(bad_extractions={"track0.flac"})
    worker = h.build(monkeypatch, [_song(0), _song(1)])
    monkeypatch.setattr(worker, "_is_outage", lambda _song, _exc: _song.normalized_path == "track0.flac")
    waits: list[float] = []
    monkeypatch.setattr(worker, "_wait_unless_interrupted", waits.append)
    worker.run()

    assert h.kinds("errored") == []
    assert h.kinds("release-one") == ["track0.flac"]
    assert waits == [module.TAG_EXTRACTION_BACKOFF_INITIAL_S]
    assert h.kinds("batch") == [["track1.flac"]]


@pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
@pytest.mark.proves("Only a file that itself cannot be read or decoded counts against its song")
def test_only_a_read_error_in_an_unavailable_folder_counts_as_an_outage() -> None:
    from unittest.mock import patch

    worker = module.TagExtractionWorker(MagicMock())
    with patch(
        "nomarr.components.infrastructure.path_comp.any_library_folder_unavailable", return_value=True
    ) as unavailable:
        assert worker._is_outage(_song(0), OSError("stale file handle")) is True
        assert worker._is_outage(_song(0), ValueError("corrupt")) is False
        unavailable.return_value = False
        assert worker._is_outage(_song(0), OSError("permission denied")) is False
