"""The vibe backfill starts by itself, as a step of the pipeline, unless a person stopped it.

A Stop holds against every automatic start (startup, periodic look, status poll, search, retry) until a person
continues it; the choice is one stored value that a restart keeps.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.helpers.constants.text_search import BackfillMode
from nomarr.helpers.dataclasses.vector_dataclass import MissingVectors
from nomarr.services.text_search_svc import TextSearchService

if TYPE_CHECKING:
    from collections.abc import Callable

FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]


def _service(
    stored: Any = None, *, missing: int = 3, analysing: Callable[[], bool] = lambda: False
) -> tuple[TextSearchService, MagicMock, MagicMock]:
    """A service with *missing* songs and *stored* as the value the store holds; the mode is not yet read."""
    db, bts = MagicMock(), MagicMock()
    db.app.get_text_search_mode.return_value = stored
    db.ml.count_songs_missing_vector.return_value = (MissingVectors("lib", missing, 0),)
    db.ml.remove_vectors_of_other_models.return_value = 0
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=0, hot_count=0)
    return TextSearchService(db, bts, lambda: "models", is_analysis_active=analysing), db, bts


def _restart(service: TextSearchService) -> None:
    """Do what the maintenance thread does first at startup."""
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.maintain_once(at_startup=True)


def _mode(service: TextSearchService) -> str:
    with patch.object(TextSearchService, "files", return_value=FILES):
        return service.status()["build"]["mode"]


# -- by itself, with nothing stored --------------------------------------------------------------


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("it starts at startup and whenever the regular check finds songs missing")
def test_with_nothing_stored_the_songs_are_prepared_without_anyone_asking() -> None:
    """A fresh install, or a library analysed before text search existed: startup starts the run."""
    service, db, bts = _service(None)
    _restart(service)
    assert _mode(service) == "on"
    assert bts.start_task.call_count == 1
    db.app.set_text_search_mode.assert_not_called()  # the default is not a person's choice


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("it starts at startup and whenever the regular check finds songs missing")
def test_a_later_look_starts_a_run_for_songs_whose_analysis_skipped_the_vector() -> None:
    """Nobody has the UI open: the periodic look finds the songs once the analysis workers are idle."""
    analysing = [True]
    service, db, bts = _service(None, analysing=lambda: analysing[0])
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.maintain_once()
        bts.start_task.assert_not_called()
        db.ml.count_songs_missing_vector.assert_not_called()
        analysing[0] = False
        service.maintain_once()
    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261224-111124-the-vibe-backfill-is-the-prepare-search-step-on-home")
@pytest.mark.unit
@pytest.mark.proves("Home shows its progress for each library")
def test_the_status_says_per_library_what_is_missing() -> None:
    """Each library card on Pipeline shows its own songs, not those of the other libraries."""
    service, db, _bts = _service(None)
    db.ml.count_songs_missing_vector.return_value = (MissingVectors("a", 3, 1), MissingVectors("b", 4, 0))
    with patch.object(TextSearchService, "files", return_value=FILES):
        status = service.status()
    assert (status["missing"], status["unreadable"]) == (7, 1)
    assert status["libraries"] == [
        {"library_uuid": "a", "missing": 3, "unreadable": 1},
        {"library_uuid": "b", "missing": 4, "unreadable": 0},
    ]


# -- a restart in each of the three modes --------------------------------------------------------


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("it starts at startup and whenever the regular check finds songs missing")
def test_a_restart_in_mode_on_starts_a_run_and_removes_vectors_of_an_older_vibe_model() -> None:
    """Stored on: the startup check drops other-model vectors (a changed model) and then makes the missing ones."""
    service, db, bts = _service("on")
    _restart(service)
    assert _mode(service) == "on"
    db.ml.remove_vectors_of_other_models.assert_called_once_with("vibe", "vibe:t")
    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("Stopped (a person pressed Stop): no automatic run until a person presses Continue.")
def test_a_restart_in_mode_stopped_starts_nothing_and_only_a_continue_lifts_it() -> None:
    """Stored stopped: a poll, a search and a look start nothing; Continue runs, turns the mode on and stores it."""
    service, db, bts = _service("stopped")
    _restart(service)
    assert _mode(service) == "stopped"
    bts.start_task.assert_not_called()
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.maintain_once()
        with pytest.raises(TextSearchUnavailableError, match="continue it in Pipeline"):
            TextSearchFacade(db, service).search("rain", 5)
        assert service.start_backfill(automatic=True) is False
        bts.start_task.assert_not_called()
        assert service.start_backfill() is True
    assert bts.start_task.call_count == 1
    assert _mode(service) == "on"
    db.app.set_text_search_mode.assert_called_once_with(BackfillMode.ON)


@pytest.mark.spec("20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart")
@pytest.mark.unit
@pytest.mark.proves("The mode survives a restart and a library clear")
def test_a_stop_is_stored_and_the_next_startup_reads_it() -> None:
    """Stop writes ``stopped``; a service that starts with that stored value is stopped."""
    first, first_db, _ = _service("on")
    first._load_mode()
    first.stop_by_person()
    first_db.app.set_text_search_mode.assert_called_once_with(BackfillMode.STOPPED)
    second, _db, bts = _service(first_db.app.set_text_search_mode.call_args.args[0])
    _restart(second)
    assert _mode(second) == "stopped"
    bts.start_task.assert_not_called()


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("Stopped (a person pressed Stop): no automatic run until a person presses Continue.")
def test_in_mode_stopped_no_failure_count_reads_as_a_retry_or_a_give_up() -> None:
    """After a Stop the card must not say a retry is waiting or that retrying was given up."""
    service, _db, _bts = _service("stopped")
    service._load_mode()
    for _ in range(5):
        service._retry.record_failure()
    with patch.object(TextSearchService, "files", return_value=FILES):
        build = service.status()["build"]
    assert (build["mode"], build["gave_up"], build["waiting_retry"]) == ("stopped", False, False)


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("retries by the shared build-retry policy")
def test_in_mode_on_a_failure_with_missing_songs_is_a_waiting_retry() -> None:
    """The counterpart: mode on reports the retry that is coming."""
    service, _db, _bts = _service("on", missing=3)
    service._load_mode()
    service._retry.record_failure()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.status()["build"]["waiting_retry"] is True


# -- a stored value that cannot be trusted -------------------------------------------------------


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.parametrize("stored", ["bogus", "ON", 1, True, ["on"]])
@pytest.mark.proves("a value that cannot be read")
def test_an_unknown_stored_value_is_the_default_with_a_warning(stored: Any, caplog: pytest.LogCaptureFixture) -> None:
    """A value that is not a stored choice says nothing about a Stop: the step runs as on a fresh install."""
    service, _db, bts = _service(stored)
    with caplog.at_level("WARNING"):
        _restart(service)
    assert _mode(service) == "on"
    assert "not known" in caplog.text
    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261224-111040-no-vibe-run-starts-while-its-stored-mode-cannot-be-asked-for")
@pytest.mark.proves("While the database cannot be asked for the stored mode, no run starts;")
@pytest.mark.unit
def test_while_the_store_cannot_be_read_nothing_starts_and_the_next_look_reads_it_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A person may have stopped it, so an unread choice starts nothing; once read, it decides."""
    service, db, bts = _service("on")
    db.app.get_text_search_mode.side_effect = RuntimeError("db down")
    with caplog.at_level("WARNING"):
        _restart(service)
    assert "Could not read whether text search was stopped" in caplog.text
    bts.start_task.assert_not_called()
    db.app.get_text_search_mode.side_effect = None
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.maintain_once()
    assert bts.start_task.call_count == 1


# -- a refused Continue, failed writes, Stop before the write, library clear -------------------------


@pytest.mark.spec("20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart")
@pytest.mark.unit
@pytest.mark.proves("a Continue that is refused leaves it unchanged")
def test_a_continue_refused_while_paused_or_without_the_model_leaves_the_mode_alone() -> None:
    """Paused (library clear) and model not installed refuse it; nothing is stored, the mode is unchanged."""
    service, db, bts = _service("stopped")
    service._load_mode()
    service.pause()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is False
    service.resume()
    with patch.object(TextSearchService, "files", return_value=None):
        assert service.start_backfill() is False
    assert service._mode is BackfillMode.STOPPED
    db.app.set_text_search_mode.assert_not_called()
    bts.start_task.assert_not_called()


@pytest.mark.spec("20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped")
@pytest.mark.unit
@pytest.mark.proves("Stopped (a person pressed Stop): no automatic run until a person presses Continue.")
def test_a_failed_store_of_a_stop_keeps_the_stop_in_memory(caplog: pytest.LogCaptureFixture) -> None:
    """The write raising leaves the in-memory Stop standing: automatic runs stay off; it is logged."""
    service, db, bts = _service("on")
    service._load_mode()
    db.app.set_text_search_mode.side_effect = RuntimeError("db down")
    with caplog.at_level("WARNING"):
        service.stop_by_person()
    assert service._mode is BackfillMode.STOPPED
    assert "Could not store the backfill mode stopped" in caplog.text
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.ensure_fresh()
    bts.start_task.assert_not_called()


@pytest.mark.spec("20261224-111124-the-vibe-backfill-reports-progress-and-stops-within-seconds")
@pytest.mark.unit
@pytest.mark.proves("Stop ends it within seconds")
def test_a_stop_reaches_the_running_work_before_the_database_write() -> None:
    """With a slow store, the stop event and the mode are already set when the write begins."""
    service, db, _bts = _service("on")
    service._load_mode()
    seen: dict[str, Any] = {}

    def slow_write(mode: object) -> None:
        seen["stop_set"] = service._stop.is_set()
        seen["mode"] = service._mode

    db.app.set_text_search_mode.side_effect = slow_write
    service.stop_by_person()
    assert seen == {"stop_set": True, "mode": BackfillMode.STOPPED}


@pytest.mark.spec("20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart")
@pytest.mark.unit
@pytest.mark.parametrize("continue_first", [True, False])
@pytest.mark.proves("The mode survives a restart and a library clear")
def test_overlapping_continue_and_stop_leave_the_store_equal_to_the_memory(continue_first: bool) -> None:
    """Whichever of two close requests writes last, the stored value is the in-memory mode at that moment."""
    service, db, _bts = _service("on" if continue_first else "stopped")
    service._load_mode()
    writes: list[str] = []
    db.app.set_text_search_mode.side_effect = lambda mode: writes.append(BackfillMode(mode).value)
    original = service._store_mode
    release = threading.Event()
    held = threading.Event()

    def late_store() -> None:
        held.set()
        release.wait(10)
        original()

    with patch.object(TextSearchService, "files", return_value=FILES):
        if continue_first:
            # Stop changes memory, then Continue completes entirely, then Stop's write arrives late.
            with patch.object(service, "_store_mode", late_store):
                stopper = threading.Thread(target=service.stop_by_person)
                stopper.start()
                assert held.wait(10)
                assert service.start_backfill() is True
                release.set()
                stopper.join(10)
        else:
            # Continue changes memory, then Stop completes entirely, then Continue's write arrives late.
            with patch.object(service, "_store_mode", late_store):
                builder = threading.Thread(target=service.start_backfill)
                builder.start()
                assert held.wait(10)
                service.stop_by_person()
                release.set()
                builder.join(10)
    assert writes[-1] == service._mode.value


@pytest.mark.spec("20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart")
@pytest.mark.unit
@pytest.mark.parametrize("stored", ["on", "stopped", None])
@pytest.mark.proves("The mode survives a restart and a library clear")
def test_a_library_clear_leaves_the_mode_and_the_store_alone(stored: str | None) -> None:
    """pause, discard and resume change neither the mode nor what is stored."""
    service, db, _bts = _service(stored)
    service._load_mode()
    before = service._mode
    service.pause()
    service.discard()
    service.resume()
    assert service._mode is before
    db.app.set_text_search_mode.assert_not_called()


# -- the store ---------------------------------------------------------------------------------
