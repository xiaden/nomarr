"""The vibe backfill's three modes: not started, on after a Build, stopped after a Stop.

Nothing may make the song vectors by itself (startup, status poll, search, retry) until a person has pressed
Build once; the mode is one stored value that a restart keeps.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.helpers.constants.text_search import TEXT_SEARCH_MODE_KEY, BackfillMode
from nomarr.persistence.api.application import AppDb
from nomarr.services.text_search_svc import TextSearchService

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]
STORED = {BackfillMode.NOT_STARTED: None, BackfillMode.ON: "on", BackfillMode.STOPPED: "stopped"}


def _service(stored: Any = None, *, missing: int = 3) -> tuple[TextSearchService, MagicMock, MagicMock]:
    """A service with *missing* songs and *stored* as the value the store holds; the mode is not yet read."""
    db, bts = MagicMock(), MagicMock()
    db.app.get_text_search_mode.return_value = stored
    db.ml.count_songs_missing_vector.return_value = missing
    db.ml.count_songs_missing_vector_among.return_value = 0
    db.ml.remove_vectors_of_other_models.return_value = 0
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=0, hot_count=0)
    return TextSearchService(db, bts, lambda: "models"), db, bts


def _restart(service: TextSearchService) -> None:
    """Run the startup path and wait for its check thread."""
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.start_maintenance()
        for thread in threading.enumerate():
            if thread.name == "text-search-startup":
                thread.join(10)


def _mode(service: TextSearchService) -> str:
    with patch.object(TextSearchService, "files", return_value=FILES):
        return service.status()["build"]["mode"]


# -- not started: nothing starts by itself -------------------------------------------------------


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_with_nothing_stored_a_restart_starts_no_run() -> None:
    """A fresh install, or one where nobody pressed Build: the startup check finds songs and starts nothing."""
    service, _db, bts = _service(None)
    _restart(service)
    assert _mode(service) == "not_started"
    bts.start_task.assert_not_called()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_status_poll_a_search_and_a_retry_start_nothing_before_the_first_build() -> None:
    """Polls (with nudge), searches that find no vector, and the retry path are all automatic starts: refused."""
    service, db, bts = _service(None)
    service._load_mode()
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.status(nudge=True)
        service.ensure_fresh()
        facade = TextSearchFacade(db, service)
        facade.status()
        with pytest.raises(TextSearchUnavailableError, match="press Build"):
            facade.search("rain", 5)
        assert service._retry.allowed() is True  # no failure holds it back; the mode alone refuses
        assert service.start_backfill(automatic=True) is False
    bts.start_task.assert_not_called()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_before_the_first_build_the_status_says_not_started_and_no_retry_is_waiting() -> None:
    """The mode is reported, and gave_up and waiting_retry stay false: no automatic run exists to give up or wait."""
    service, _db, _bts = _service(None)
    service._load_mode()
    for _ in range(5):
        service._retry.record_failure()  # an old failure count must not read as a pending retry
    with patch.object(TextSearchService, "files", return_value=FILES):
        build = service.status()["build"]
    assert (build["mode"], build["gave_up"], build["waiting_retry"]) == ("not_started", False, False)


# -- Build turns it on and stores it -------------------------------------------------------------


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_build_turns_the_mode_on_stores_it_and_makes_the_run() -> None:
    """The first Build starts the run, sets mode on in memory and stores the value."""
    service, db, bts = _service(None)
    service._load_mode()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is True
    assert _mode(service) == "on"
    db.app.set_text_search_mode.assert_called_once_with(BackfillMode.ON)
    assert bts.start_task.call_count == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_after_a_build_automatic_runs_start_again_by_poll() -> None:
    """Mode on is today's behaviour: a poll that finds missing songs starts a run (after the first run ended)."""
    service, _db, bts = _service("on")
    service._load_mode()
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.status(nudge=True)
    assert bts.start_task.call_count == 1


# -- a restart in each of the three modes --------------------------------------------------------


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_restart_in_mode_on_starts_a_run_and_removes_vectors_of_an_older_vibe_model() -> None:
    """Stored on: the startup check drops other-model vectors (a changed model) and then makes the missing ones."""
    service, db, bts = _service("on")
    _restart(service)
    assert _mode(service) == "on"
    db.ml.remove_vectors_of_other_models.assert_called_once_with("vibe", "vibe:t")
    assert bts.start_task.call_count == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_restart_in_mode_stopped_starts_nothing_and_only_a_build_lifts_it() -> None:
    """Stored stopped: no automatic run; Build runs and turns the mode on."""
    service, db, bts = _service("stopped")
    _restart(service)
    assert _mode(service) == "stopped"
    bts.start_task.assert_not_called()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill(automatic=True) is False
        assert service.start_backfill() is True
    assert _mode(service) == "on"
    db.app.set_text_search_mode.assert_called_once_with(BackfillMode.ON)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_in_mode_stopped_no_failure_count_reads_as_a_retry_or_a_give_up() -> None:
    """After a Stop the card must not say a retry is waiting or that retrying was given up."""
    service, _db, _bts = _service("stopped")
    service._load_mode()
    for _ in range(5):
        service._retry.record_failure()
    with patch.object(TextSearchService, "files", return_value=FILES):
        build = service.status()["build"]
    assert (build["mode"], build["gave_up"], build["waiting_retry"]) == ("stopped", False, False)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize("stored", ["stopped", None])
@pytest.mark.parametrize("failures", [1, 2])
def test_outside_mode_on_one_or_two_failures_with_missing_songs_are_not_a_waiting_retry(
    stored: str | None, failures: int
) -> None:
    """Retries exist only in mode on: with songs missing and a retry still allowed, other modes report none."""
    service, _db, _bts = _service(stored, missing=3)
    service._load_mode()
    for _ in range(failures):
        service._retry.record_failure()
    assert not service._retry.exhausted
    with patch.object(TextSearchService, "files", return_value=FILES):
        build = service.status()["build"]
    assert build["waiting_retry"] is False
    assert build["gave_up"] is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_in_mode_on_a_failure_with_missing_songs_is_a_waiting_retry() -> None:
    """The counterpart: mode on reports the retry that is coming."""
    service, _db, _bts = _service("on", missing=3)
    service._load_mode()
    service._retry.record_failure()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.status()["build"]["waiting_retry"] is True


# -- a stored value that cannot be trusted -------------------------------------------------------


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize("stored", ["bogus", "not_started", "ON", 1, True, ["on"]])
def test_an_unknown_stored_value_means_not_started_with_a_warning(
    stored: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """A value that is not a stored mode never starts a run of days; it is logged."""
    service, _db, bts = _service(stored)
    with caplog.at_level("WARNING"):
        _restart(service)
    assert _mode(service) == "not_started"
    assert "not known" in caplog.text
    bts.start_task.assert_not_called()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_an_unreadable_store_at_startup_means_not_started_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    """The read raising is a doubt: no run, and a warning."""
    service, db, bts = _service("on")
    db.app.get_text_search_mode.side_effect = RuntimeError("db down")
    with caplog.at_level("WARNING"):
        _restart(service)
    assert _mode(service) == "not_started"
    assert "Could not read the backfill mode" in caplog.text
    bts.start_task.assert_not_called()


# -- refused Builds, failed writes, Stop before the write, library clear -------------------------


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_build_refused_while_paused_or_without_the_model_leaves_the_mode_alone() -> None:
    """Paused (library clear) and model not installed refuse the Build; nothing is stored, the mode is unchanged."""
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

    fresh, fresh_db, _ = _service(None)
    fresh._load_mode()
    fresh.pause()
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert fresh.start_backfill() is False
    assert fresh._mode is BackfillMode.NOT_STARTED
    fresh_db.app.set_text_search_mode.assert_not_called()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_failed_store_of_a_build_still_runs_and_is_on_in_memory(caplog: pytest.LogCaptureFixture) -> None:
    """The run happens and the mode is on; the failed write is logged."""
    service, db, bts = _service(None)
    service._load_mode()
    db.app.set_text_search_mode.side_effect = RuntimeError("db down")
    with caplog.at_level("WARNING"), patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is True
    assert bts.start_task.call_count == 1
    assert service._mode is BackfillMode.ON
    assert "Could not store the backfill mode on" in caplog.text


@pytest.mark.spec(SPEC)
@pytest.mark.unit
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize("build_first", [True, False])
def test_overlapping_build_and_stop_leave_the_store_equal_to_the_memory(build_first: bool) -> None:
    """Whichever of two close requests writes last, the stored value is the in-memory mode at that moment."""
    service, db, _bts = _service("on" if build_first else "stopped")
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
        if build_first:
            # Stop changes memory, then Build completes entirely, then Stop's write arrives late.
            with patch.object(service, "_store_mode", late_store):
                stopper = threading.Thread(target=service.stop_by_person)
                stopper.start()
                assert held.wait(10)
                assert service.start_backfill() is True
                release.set()
                stopper.join(10)
        else:
            # Build changes memory, then Stop completes entirely, then Build's write arrives late.
            with patch.object(service, "_store_mode", late_store):
                builder = threading.Thread(target=service.start_backfill)
                builder.start()
                assert held.wait(10)
                service.stop_by_person()
                release.set()
                builder.join(10)
    assert writes[-1] == service._mode.value


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize("stored", ["on", "stopped", None])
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_mode_is_stored_once_outside_the_settings_and_never_as_not_started() -> None:
    """One key that is not a ``config_`` key; only ``on`` and ``stopped`` are written; nothing stored reads None."""
    assert not TEXT_SEARCH_MODE_KEY.startswith("config_")
    store: dict[str, Any] = {}
    repo = MagicMock()
    repo.get_config_option.side_effect = lambda key: SimpleNamespace(value=store[key]) if key in store else None
    repo.set_config_option.side_effect = store.__setitem__
    app = AppDb(session=MagicMock(), app_repo=repo, song_state_repo=MagicMock(), pipeline_repo=MagicMock())
    assert app.get_text_search_mode() is None
    app.set_text_search_mode("on")
    assert store == {TEXT_SEARCH_MODE_KEY: "on"}
    app.set_text_search_mode(BackfillMode.STOPPED)
    assert app.get_text_search_mode() == "stopped"
    assert type(store[TEXT_SEARCH_MODE_KEY]) is str
    with pytest.raises(ValueError, match="not stored"):
        app.set_text_search_mode("not_started")
