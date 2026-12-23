"""The vibe backfill: starts itself once a person pressed Build, makes missing vectors, skips unreadable songs, stops on request.

The work happens in a separate process; these tests give the service a stand-in process (see ``vibe_backfill_fakes``)
that sends the messages the real one sends.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from vibe_backfill_fakes import Children, FakeChild, work_through

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_STOP_GRACE_SECONDS, BackfillMode
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
from nomarr.services.text_search_svc import BACKFILL_TASK_ID, TextSearchService
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]


def _item(n: int) -> SongToEmbed:
    return SongToEmbed(song=SongIdentity(library=LIB, normalized_path=f"{n}.flac"), path=f"/m/{n}.flac")


def _service(
    missing: list[SongToEmbed], mode: BackfillMode = BackfillMode.ON, *scripts: object
) -> tuple[TextSearchService, MagicMock, MagicMock]:
    """A service as it is after a restart in *mode*; its backfill process works through *missing* (or runs *scripts*)."""
    db, bts = MagicMock(), MagicMock()
    db.app.get_text_search_mode.return_value = None if mode is BackfillMode.NOT_STARTED else mode.value
    pending = list(missing)
    db.ml.count_songs_missing_vector.side_effect = lambda *_: len(pending)
    db.ml.count_songs_missing_vector_among.side_effect = lambda _b, _t, paths: len(
        [p for p in pending if p.path in paths]
    )
    children = Children(*(scripts or (work_through(pending, unreadable),)))
    service = TextSearchService(db, bts, lambda: "models", child_factory=children)
    service._load_mode()
    service._pending = pending  # type: ignore[attr-defined]
    service._children = children  # type: ignore[attr-defined]
    return service, db, bts


unreadable: set[str] = set()


@pytest.fixture(autouse=True)
def _fresh_unreadable() -> None:
    unreadable.clear()


def _run(service: TextSearchService, *, unreadable_paths: set[str] = frozenset()) -> None:  # type: ignore[assignment]
    unreadable.update(unreadable_paths)
    with patch.object(TextSearchService, "files", return_value=FILES):
        service._backfill.running = True
        service._run_backfill()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_every_missing_vector_is_made_and_the_new_ones_are_moved_to_the_searchable_tier() -> None:
    """All songs get a vector, progress counts them, and the run ends with a promotion."""
    service, db, _ = _service([_item(n) for n in range(5)])
    _run(service)
    assert service._pending == []  # type: ignore[attr-defined]
    status = service._backfill
    assert (status.done, status.total, status.skipped, status.running) == (5, 5, 0, False)
    db.ml.index_backbone_embeddings.assert_called_with("vibe")


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_an_unreadable_song_is_skipped_once_and_does_not_restart_the_run() -> None:
    """The run ends when only unreadable songs are left, and an automatic check does not start another for them."""
    service, _db, bts = _service([_item(n) for n in range(3)])
    _run(service, unreadable_paths={"/m/1.flac"})
    status = service._backfill
    assert (status.done, status.skipped) == (2, 1)
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.ensure_fresh() == 0  # the unreadable song is not counted as missing
    bts.start_task.assert_not_called()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_song_gone_during_the_run_is_skipped_but_not_remembered_as_unreadable() -> None:
    """The process reports a deleted or moved song as gone: it counts as skipped, and is not held back for a day."""
    pending = [_item(n) for n in range(3)]
    service, _db, _ = _service(pending, BackfillMode.ON, work_through(pending, gone={"/m/1.flac"}))
    _run(service)
    assert (service._backfill.done, service._backfill.skipped, service._backfill.error) == (2, 1, None)
    assert service._unreadable == {}


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_missing_songs_start_one_automatic_run_and_a_second_trigger_starts_none() -> None:
    """A request that finds songs without a vector starts the background task once."""
    service, _, bts = _service([_item(0)])
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.ensure_fresh() == 1
        service.ensure_fresh()
    assert bts.start_task.call_count == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_without_the_model_nothing_starts_and_a_stop_ends_a_run_before_a_process_starts() -> None:
    """No model, no run; a run that is stopped before it begins never starts the process."""
    service, _db, bts = _service([_item(n) for n in range(4)])
    with patch.object(TextSearchService, "files", return_value=None):
        assert service.start_backfill() is False
        assert service.ensure_fresh() == 0
    bts.start_task.assert_not_called()
    service.stop()
    _run(service)
    assert service._children.started == []  # type: ignore[attr-defined]
    assert len(service._pending) == 4  # type: ignore[attr-defined]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_signal_stop_stops_the_run_without_waiting_and_stop_waits_a_bounded_time() -> None:
    """The shutdown tells the run first (no wait) and awaits it later, never for longer than the grace time plus 5 s."""
    service, _db, bts = _service([_item(0)])
    service.signal_stop()
    assert service._stop.is_set()
    bts.cancel_and_join.assert_not_called()
    service.stop()
    bts.cancel_and_join.assert_called_once_with(BACKFILL_TASK_ID, VIBE_BACKFILL_STOP_GRACE_SECONDS + 5.0)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_failing_process_is_retried_by_the_policy_not_at_once() -> None:
    """The process says why it failed: the person reads it, and the automatic path waits."""

    def fails(child: FakeChild) -> None:
        child.send(Final(FinalKind.FAILED, "db down"))

    service, _db, _ = _service([_item(0)], BackfillMode.ON, fails)
    _run(service)
    assert service._backfill.error == "db down"
    assert service._retry.failures == 1
    assert service._retry.allowed() is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize(("exit_code", "words"), [(-9, "signal 9"), (3, "exit code 3")])
def test_a_process_that_ends_without_its_last_message_fails_the_run_in_words_a_person_can_read(
    exit_code: int, words: str
) -> None:
    """A crash (the out-of-memory killer, a segfault) has no last message: the exit code is what the person is told."""

    def crashes(child: FakeChild) -> None:
        child.exitcode = exit_code

    service, _db, _ = _service([_item(0)], BackfillMode.ON, crashes)
    _run(service)
    assert words in (service._backfill.error or "")
    assert service._retry.failures == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_database_that_cannot_be_read_fails_the_run_and_never_raises() -> None:
    """The supervisor's own database errors go through the retry policy, not out of the task."""
    service, db, _ = _service([_item(0)])
    db.ml.count_songs_missing_vector.side_effect = RuntimeError("db down")
    _run(service)
    assert service._backfill.error == "db down"
    assert (service._retry.failures, service._backfill.running) == (1, False)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_stop_by_a_person_blocks_automatic_starts_until_the_next_build() -> None:
    """Stop shows in the status, automatic starts are refused, a Build lifts it; plain stop (shutdown) does not set it."""
    service, db, bts = _service([_item(0)])
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=0, hot_count=0)
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.stop()
        assert service.status()["build"]["mode"] == "on"
        service.stop_by_person()
        assert service.status()["build"]["mode"] == "stopped"
        assert service.start_backfill(automatic=True) is False
        service.ensure_fresh()
        bts.start_task.assert_not_called()
        assert service.start_backfill() is True
        assert service.status()["build"]["mode"] == "on"


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_build_pressed_while_the_stopped_run_is_still_ending_turns_the_mode_on_and_renews_the_retries() -> None:
    """The run is still there, so no second one starts; the status poll starts the next one once it has ended."""
    service, _db, bts = _service([_item(0)])
    service._backfill.running = True
    service.stop_by_person()
    for _ in range(5):
        service._retry.record_failure()
    assert service._retry.allowed() is False
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is False
    bts.start_task.assert_not_called()
    assert service.status()["build"]["mode"] == "on"
    assert service._retry.allowed() is True


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_stopped_run_is_not_logged_as_finished_and_promotes_what_it_made(caplog: pytest.LogCaptureFixture) -> None:
    """A stop ends the process, says so, keeps the retry state and still moves the vectors made to the searchable tier."""
    pending = [_item(n) for n in range(3)]
    service, db, _ = _service(
        pending, BackfillMode.ON, work_through(pending, after_song=lambda _i: service._stop.set())
    )
    with caplog.at_level("INFO"):
        _run(service)
    assert "finished" not in caplog.text
    assert "stopped" in caplog.text
    assert service._retry.failures == 0
    db.ml.index_backbone_embeddings.assert_called_with("vibe")


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_an_error_still_promotes_and_a_failing_promotion_does_not_escape() -> None:
    """Vectors made before a failure are promoted; if that fails too the task still returns."""
    pending = [_item(0), _item(1)]

    def one_then_fails(child: FakeChild) -> None:
        child.send(SongDone(VibeOutcome.MADE, "/m/0.flac"))
        child.send(Final(FinalKind.FAILED, "db down"))

    service, db, _ = _service(pending, BackfillMode.ON, one_then_fails)
    db.ml.index_backbone_embeddings.side_effect = RuntimeError("promotion down")
    _run(service)  # must not raise
    assert service._backfill.error == "db down"
    assert service._backfill.done == 1
    assert db.ml.index_backbone_embeddings.call_count >= 1
    assert service._backfill.running is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_vectors_of_another_model_are_removed_at_the_start_of_a_run_and_at_startup() -> None:
    """Both entry points ask the store to drop vibe vectors whose model differs from the installed tag."""
    service, db, _ = _service([_item(0)])
    db.ml.remove_vectors_of_other_models.return_value = 0
    _run(service)
    db.ml.remove_vectors_of_other_models.assert_called_once_with("vibe", "vibe:t")
    db.ml.remove_vectors_of_other_models.reset_mock()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service._drop_other_model_vectors() == 0
    db.ml.remove_vectors_of_other_models.assert_called_once_with("vibe", "vibe:t")


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.unit
def test_status_counts_missing_songs_once_and_readiness_does_not_count() -> None:
    """One status call is one count (nudge included); the search's readiness check counts none."""
    service, db, _ = _service([_item(0)])
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=2, hot_count=1)
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.status(nudge=True)
        assert db.ml.count_songs_missing_vector.call_count == 1
        assert service.readiness() == (True, True)
        assert db.ml.count_songs_missing_vector.call_count == 1


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.unit
def test_the_encoder_unloads_when_idle_is_rebuilt_on_a_new_model_and_the_timer_is_a_daemon() -> None:
    """Each query restarts one daemon timer; its callback unloads the encoder; a new tag builds a new encoder."""
    service, _, _ = _service([])
    made: list[MagicMock] = []

    def make(files: object, _threads: int) -> MagicMock:
        encoder = MagicMock()
        encoder.embed_query.return_value = np.zeros(2)
        made.append(encoder)
        return encoder

    other = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:new")  # type: ignore[arg-type]
    with (
        patch("nomarr.services.text_search_svc.VibeTextEncoder", side_effect=make),
        patch.object(TextSearchService, "files", side_effect=[FILES, FILES, other]),
    ):
        service.embed_query("a")
        first_timer = service._idle_timer
        assert first_timer is not None
        assert first_timer.daemon is True
        service.embed_query("b")
        assert len(made) == 1
        assert first_timer is not service._idle_timer
        service._unload_encoder()
        made[0].unload.assert_called_once()
        service.embed_query("c")  # tag changed: a fresh encoder
        assert len(made) == 2
    service._idle_timer.cancel()  # type: ignore[union-attr]
