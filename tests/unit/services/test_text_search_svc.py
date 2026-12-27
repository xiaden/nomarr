"""The vibe backfill: starts itself once a person pressed Build, makes missing vectors, skips unreadable songs, stops on request.

The work happens in a separate process; these tests give the service a stand-in process (see ``vibe_backfill_fakes``)
that sends the messages the real one sends.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from vibe_backfill_fakes import Children, FakeChild, missing_counter, work_through

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_STOP_GRACE_SECONDS, BackfillMode
from nomarr.helpers.constants.user_errors import VIBE_BACKFILL_FAILED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
from nomarr.services.text_search_svc import BACKFILL_TASK_ID, TextSearchService
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]


def _item(n: int) -> SongToEmbed:
    return SongToEmbed(song=SongIdentity(library=LIB, normalized_path=f"{n}.flac"), path=f"/m/{n}.flac")


def _service(
    missing: list[SongToEmbed], mode: BackfillMode = BackfillMode.ON, *scripts: object
) -> tuple[TextSearchService, MagicMock, MagicMock]:
    """A service as it is after a restart in *mode*; its backfill process works through *missing* (or runs *scripts*)."""
    db, bts = MagicMock(), MagicMock()
    db.app.get_text_search_mode.return_value = mode.value
    pending = list(missing)
    db.ml.count_songs_missing_vector.side_effect = missing_counter(pending)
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


@pytest.mark.spec("20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks")
@pytest.mark.proves("The vibe vectors move the same way.")
@pytest.mark.unit
def test_every_missing_vector_is_made_and_the_new_ones_are_moved_to_the_searchable_tier() -> None:
    """All songs get a vector, progress counts them, and the run ends with a promotion."""
    service, db, _ = _service([_item(n) for n in range(5)])
    _run(service)
    assert service._pending == []  # type: ignore[attr-defined]
    status = service._backfill
    assert (status.done, status.total, status.skipped, status.running) == (5, 5, 0, False)
    db.ml.index_backbone_embeddings.assert_called_with("vibe")


@pytest.mark.spec("20261224-131930-a-song-the-vibe-run-cannot-read-is-left-alone-for-a-day")
@pytest.mark.proves(
    "The song is not counted as missing meanwhile, and is tried again after the day or when a person presses Continue."
)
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


@pytest.mark.spec("20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-")
@pytest.mark.proves("Songs without a current one get it from a background run that Nomarr starts on its own")
@pytest.mark.unit
def test_missing_songs_start_one_automatic_run_and_a_second_trigger_starts_none() -> None:
    """A request that finds songs without a vector starts the background task once."""
    service, _, bts = _service([_item(0)])
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.ensure_fresh() == 1
        service.ensure_fresh()
    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
@pytest.mark.proves("are told to stop and are waited for only a bounded time")
@pytest.mark.unit
def test_signal_stop_stops_the_run_without_waiting_and_stop_waits_a_bounded_time() -> None:
    """The shutdown tells the run first (no wait) and awaits it later, never for longer than the grace time plus 5 s."""
    service, _db, bts = _service([_item(0)])
    service.signal_stop()
    assert service._stop.is_set()
    bts.cancel_and_join.assert_not_called()
    service.stop()
    bts.cancel_and_join.assert_called_once_with(BACKFILL_TASK_ID, VIBE_BACKFILL_STOP_GRACE_SECONDS + 5.0)


@pytest.mark.spec("20261225-230618-no-failure-is-silent")
@pytest.mark.proves("Database failures are Nomarr's to fix: it retries or repairs them.")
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


@pytest.mark.spec("20261225-230618-no-failure-is-silent")
@pytest.mark.proves("No failure is silent.")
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


@pytest.mark.spec("20261225-230618-no-failure-is-silent")
@pytest.mark.proves("Database failures are Nomarr's to fix: it retries or repairs them.")
@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves(
    "the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings"
)
@pytest.mark.unit
def test_a_database_that_cannot_be_read_fails_the_run_and_never_raises() -> None:
    """The supervisor's own database errors go through the retry policy, not out of the task."""
    service, db, _ = _service([_item(0)])
    db.ml.count_songs_missing_vector.side_effect = RuntimeError("db down at postgresql://u:p@host/db")
    _run(service)
    assert service._backfill.error == VIBE_BACKFILL_FAILED
    assert (service._retry.failures, service._backfill.running) == (1, False)


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.proves("no automatic run starts until a person presses Continue")
@pytest.mark.unit
def test_a_build_pressed_while_the_stopped_run_is_still_ending_turns_the_mode_on_and_renews_the_retries() -> None:
    """The run is still there, so no second one starts; the status poll starts the next one once it has ended."""
    service, db, bts = _service([_item(0)])
    db.ml.embedding_counts.return_value = MagicMock(cold_count=0, hot_count=0)
    service._backfill.running = True
    service.stop_by_person()
    for _ in range(5):
        service._retry.record_failure()
    assert service._retry.allowed() is False
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is False
        assert service.status()["build"]["mode"] == "on"
    bts.start_task.assert_not_called()
    assert service._retry.allowed() is True
