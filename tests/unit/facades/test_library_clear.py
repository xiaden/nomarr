"""Library clear and removal stop all library work first and leave nothing built from the removed songs."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.library import LibraryFacade
from nomarr.helpers.dataclasses.library_dataclass import Library

_ADMIN = "nomarr.facades.library.admin"


def _facade(*, library_root: str | None = "/music") -> tuple[LibraryFacade, MagicMock]:
    """A facade whose collaborators all report to one mock, so call order can be read back."""
    calls = MagicMock()
    cfg = MagicMock()
    cfg.library_root = library_root
    facade = LibraryFacade(cfg=cfg, db=calls.db, pipeline=calls.pipeline, file_watcher_service=calls.watchers)
    services = facade.data_services
    services.ml_workers = calls.ml_workers
    services.ml_workers.is_running.return_value = True
    services.tag_worker = calls.tag_worker
    services.tag_worker.pause.return_value = True
    services.section_index = calls.section_index
    services.section_index.stop_and_wait.return_value = True
    services.sound_neighbours = calls.sound_neighbours
    services.sound_neighbours.stop_and_wait.return_value = True
    return facade, calls


def _order(calls: MagicMock) -> list[str]:
    return [name for name, _args, _kwargs in calls.mock_calls if not name.endswith("is_running")]


@pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
@pytest.mark.unit
@pytest.mark.proves("Afterwards the watchers and the workers that were running start again")
def test_a_clear_stops_all_library_work_before_clearing_and_starts_it_again_after() -> None:
    """See the record this names."""
    facade, calls = _facade()
    with patch(f"{_ADMIN}.clear_library_data", calls.clear):
        facade.clear_library_data()

    order = _order(calls)
    stops = [
        "watchers.stop_all",
        "ml_workers.stop_all_workers",
        "tag_worker.pause",
        "section_index.stop_and_wait",
        "sound_neighbours.stop_and_wait",
        "pipeline.stop_all_jobs",
    ]
    assert order[: len(stops)] == stops
    assert order.index("clear") > order.index("pipeline.stop_all_jobs")
    assert order[-3:] == ["tag_worker.resume", "ml_workers.start_all_workers", "watchers.sync_watchers"]


@pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
@pytest.mark.unit
@pytest.mark.proves("If any of that work does not stop in time the clear is refused")
def test_work_that_does_not_stop_refuses_the_clear_and_everything_starts_again() -> None:
    """See the record this names."""
    facade, calls = _facade()
    calls.pipeline.stop_all_jobs.side_effect = RuntimeError("calibration apply is still running")
    with patch(f"{_ADMIN}.clear_library_data", calls.clear), pytest.raises(RuntimeError, match="still running"):
        facade.clear_library_data()

    calls.clear.assert_not_called()
    calls.section_index.discard.assert_not_called()
    calls.tag_worker.resume.assert_called_once_with()
    calls.ml_workers.start_all_workers.assert_called_once_with()
    calls.watchers.sync_watchers.assert_called_once_with()


@pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
@pytest.mark.unit
@pytest.mark.proves("the workers that were running start again")
def test_ml_workers_that_were_not_running_are_not_started_by_a_clear() -> None:
    """See the record this names."""
    facade, calls = _facade()
    calls.ml_workers.is_running.return_value = False
    with patch(f"{_ADMIN}.clear_library_data", calls.clear):
        facade.clear_library_data()

    calls.ml_workers.stop_all_workers.assert_not_called()
    calls.ml_workers.start_all_workers.assert_not_called()


@pytest.mark.spec("20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r")
@pytest.mark.unit
@pytest.mark.proves("It needs a configured library root")
def test_a_clear_without_a_library_root_is_refused_before_anything_stops() -> None:
    """See the record this names."""
    facade, calls = _facade(library_root=None)
    with (
        patch(f"{_ADMIN}.clear_library_data", calls.clear),
        pytest.raises(ValueError, match="Library root not configured"),
    ):
        facade.clear_library_data()

    assert _order(calls) == []
    calls.clear.assert_not_called()


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
@pytest.mark.proves(
    "nothing computed from the removed songs (indexes, calibration, remembered verdicts or job results) is served afterwards."
)
def test_a_clear_discards_the_indexes_and_forgets_remembered_results() -> None:
    """See the record this names."""
    facade, calls = _facade()
    with (
        patch(f"{_ADMIN}.clear_library_data", calls.clear),
        patch(f"{_ADMIN}.EXTERNAL_CHANGES", calls.external_changes),
    ):
        facade.clear_library_data()

    order = _order(calls)
    for forgotten in (
        "section_index.discard",
        "sound_neighbours.discard",
        "external_changes.clear",
        "pipeline.forget_job_results",
    ):
        assert order.index(forgotten) > order.index("clear")


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
@pytest.mark.proves(
    "nothing computed from the removed songs (indexes, calibration, remembered verdicts or job results) is served afterwards."
)
def test_removing_a_library_stops_the_same_work_and_discards_what_was_built_from_its_songs() -> None:
    """See the record this names."""
    facade, calls = _facade()
    library = Library(name="Music", root_path="/music", library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3")
    with (
        patch(f"{_ADMIN}.delete_library", calls.delete, create=False),
        patch(f"{_ADMIN}.EXTERNAL_CHANGES", calls.external_changes),
    ):
        calls.delete.return_value = True
        assert facade.delete_library(library) is True

    order = _order(calls)
    assert order.index("ml_workers.stop_all_workers") < order.index("delete")
    assert order.index("pipeline.quiesce_library") < order.index("delete")
    assert order.index("section_index.discard") > order.index("delete")
    assert order.index("sound_neighbours.discard") > order.index("delete")
    assert order[-1] == "watchers.sync_watchers"
