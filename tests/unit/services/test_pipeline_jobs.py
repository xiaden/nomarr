"""Library job lifecycle evidence for the pipeline service.

Each test names the issue whose reported failure it proves fixed.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.calibration import CalibrationConfig, CalibrationFacade
from nomarr.helpers.constants.pipeline_states import (
    SCAN_NOT_SCANNED,
    SCAN_STATE_FIELD,
    WRITE_COMPLETE,
    WRITE_NOT_WRITTEN,
    WRITE_STATE_FIELD,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.format_conversion_dto import ConversionResult
from nomarr.helpers.dto.library_dto import WriteTagsResult
from nomarr.services.background_tasks_svc import BackgroundTaskService
from nomarr.services.pipeline_svc import LibraryPipelineService, PipelineConfig

_MODULE = "nomarr.services.pipeline_svc"
LIBRARY = Library(name="Main", root_path="/music", library_uuid="11111111-1111-1111-1111-111111111111")


def _pipeline(bts: object | None = None, on_tags_written: MagicMock | None = None) -> LibraryPipelineService:
    return LibraryPipelineService(
        db=MagicMock(),
        bts=bts or BackgroundTaskService(),
        cfg=PipelineConfig(models_dir="/models", namespace="nom", version_tag_key="nom:version", tagger_version="t"),
        config_service=MagicMock(),
        on_tags_written=on_tags_written,
    )


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.spec("20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state")
@pytest.mark.unit
@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves("A library reads as scanning only while a scan is alive")
def test_scan_that_cannot_start_releases_the_scanning_state() -> None:
    bts = MagicMock()
    bts.start_task.side_effect = RuntimeError("runner unavailable")
    pipeline = _pipeline(bts)

    with (
        patch(f"{_MODULE}.scan_setup_workflow") as admit,
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch(f"{_MODULE}.update_scan_progress"),
        pytest.raises(RuntimeError),
    ):
        pipeline.start_scan(LIBRARY)

    admit.assert_called_once()
    transition.assert_called_once_with(pipeline.db, LIBRARY, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
@pytest.mark.unit
@pytest.mark.proves("admitted through one shared boundary")
def test_manual_tag_write_is_admitted_and_completes_through_the_pipeline() -> None:
    tags_written = MagicMock()
    pipeline = _pipeline(on_tags_written=tags_written)
    drained = WriteTagsResult(processed=3, remaining=0, failed=0, outcome="complete")

    with (
        patch(f"{_MODULE}.reconcile_library_tags_workflow", return_value=drained),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
    ):
        task_id = pipeline.start_write(LIBRARY, "files")
        pipeline.bts._tasks[task_id][0].join(5)

    pipeline.db.library.regions.admit_tag_write.assert_called_once_with(LIBRARY)
    transition.assert_called_once_with(pipeline.db, LIBRARY, WRITE_STATE_FIELD, WRITE_COMPLETE)
    tags_written.assert_called_once()


@pytest.mark.spec("20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple")
@pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
@pytest.mark.unit
@pytest.mark.proves("a Navidrome rescan occurs only after a full drain")
def test_partial_tag_write_stays_resumable_and_skips_the_rescan() -> None:
    """ADR-051 item 4: only a full drain marks the library written."""
    tags_written = MagicMock()
    pipeline = _pipeline(on_tags_written=tags_written)
    partial = WriteTagsResult(processed=1, remaining=2, failed=2, outcome="partial")

    with (
        patch(f"{_MODULE}.reconcile_library_tags_workflow", return_value=partial),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
    ):
        task_id = pipeline.start_write(LIBRARY)
        pipeline.bts._tasks[task_id][0].join(5)

    transition.assert_called_once_with(pipeline.db, LIBRARY, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
    tags_written.assert_not_called()


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.unit
def test_clearing_calibration_is_refused_while_apply_runs() -> None:
    pipeline = MagicMock()
    pipeline.is_calibration_generation_running.return_value = False
    pipeline.is_calibration_apply_running.return_value = True
    facade = CalibrationFacade(
        db=MagicMock(), cfg=CalibrationConfig(models_dir="/m", namespace="nom"), pipeline=pipeline
    )

    with patch("nomarr.facades.calibration.clear_all_calibration_data") as clear, pytest.raises(RuntimeError):
        facade.clear_calibration()

    clear.assert_not_called()


@pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
@pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
@pytest.mark.unit
@pytest.mark.proves("Changing settings shall update the corresponding automation behavior")
def test_watcher_restarts_when_library_watch_settings_change(tmp_path) -> None:
    from nomarr.services.file_watcher_svc import FileWatcherService

    watcher = FileWatcherService(db=MagicMock(), pipeline=MagicMock())
    started: list[str] = []

    def fake_start(library_id: str) -> None:
        mode = settings[library_id]["watch_mode"]
        watcher.observers[library_id] = MagicMock()
        watcher._watching[library_id] = (mode, str(tmp_path))
        started.append(mode)

    settings = {"Main": {"id": "Main", "root_path": str(tmp_path), "watch_mode": "event"}}
    with (
        patch(
            "nomarr.services.file_watcher_svc.list_watchable_libraries", side_effect=lambda _db: list(settings.values())
        ),
        patch.object(watcher, "start_watching_library", side_effect=fake_start),
        patch.object(
            watcher,
            "stop_watching_library",
            side_effect=lambda lid: (watcher.observers.pop(lid), watcher._watching.pop(lid)),
        ),
    ):
        watcher.sync_watchers()
        watcher.sync_watchers()  # unchanged settings: no restart
        settings["Main"]["watch_mode"] = "poll"
        watcher.sync_watchers()
        del settings["Main"]
        watcher.sync_watchers()

    assert started == ["event", "poll"]
    assert watcher.observers == {}


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/music/AJR/Living Room/13. Growing Old.m4a", "AJR/Living Room/13. Growing Old.m4a"),
        ("AJR/Living Room/13. Growing Old.m4a", "AJR/Living Room/13. Growing Old.m4a"),
        ("./.hidden/track.flac", ".hidden/track.flac"),
    ],
)
@pytest.mark.proves("its normalized library-relative path")
def test_song_lookup_by_absolute_path_is_library_relative(path: str, expected: str) -> None:
    """Calibration apply finds songs by absolute path."""
    from nomarr.components.library.library_song_query_comp import get_library_song

    db = MagicMock()
    get_library_song(db, path, library=Library(name="Music", root_path="/music", library_uuid=LIBRARY.library_uuid))

    assert db.library.get_song_by_normalized_path.call_args.args[1] == expected


@pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
@pytest.mark.unit
@pytest.mark.proves("hidden and temporary files are ignored")
def test_watcher_ignores_reads_and_sees_atomic_renames(tmp_path) -> None:
    """Files installed by an atomic rename are seen, and scans do not trigger themselves."""
    from watchdog.events import FileClosedNoWriteEvent, FileMovedEvent, FileOpenedEvent

    from nomarr.services.file_watcher_svc import LibraryEventHandler

    seen: list[str] = []
    handler = LibraryEventHandler(
        library_id="Music", library_root=tmp_path, callback=lambda _lib, rel: seen.append(rel)
    )
    track = str(tmp_path / "a" / "song.flac")

    handler.on_any_event(FileOpenedEvent(track))
    handler.on_any_event(FileClosedNoWriteEvent(track))
    handler.on_any_event(FileMovedEvent(str(tmp_path / "a" / ".song.flac.part"), track))

    assert seen == ["a/song.flac"]


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.unit
@pytest.mark.proves("destructive maintenance operations are admitted through one shared boundary")
def test_clean_nom_tags_refuses_while_a_tag_write_runs() -> None:
    from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
    from nomarr.helpers.exceptions import LibraryOperationConflict

    db = MagicMock()
    db.library.list_libraries.return_value = [LIBRARY]
    pipeline = MagicMock()
    pipeline.is_write_running.return_value = True
    facade = TaggingFacade(
        database=db,
        cfg=TaggingFacadeConfig(models_dir="/m", namespace="nom", version_tag_key="v"),
        pipeline=pipeline,
        config_service=MagicMock(),
    )

    with pytest.raises(LibraryOperationConflict):
        facade.clean_nom_tags()

    db.library.remove_unowned_namespace_tags.assert_not_called()


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.unit
@pytest.mark.proves("destructive maintenance operations are admitted through one shared boundary")
def test_clean_nom_tags_refuses_while_a_library_scans() -> None:
    """A scan re-reads these tags from the files, so cleaning during one can bring them back."""
    from types import SimpleNamespace

    from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
    from nomarr.helpers.constants.pipeline_states import SCAN_IN_PROGRESS
    from nomarr.helpers.exceptions import LibraryOperationConflict

    db = MagicMock()
    db.library.list_libraries.return_value = [LIBRARY]
    pipeline = MagicMock()
    pipeline.is_write_running.return_value = False
    pipeline.get_pipeline_status.return_value = SimpleNamespace(
        scan_state=SCAN_IN_PROGRESS, tag_write_state="not_written"
    )
    facade = TaggingFacade(
        database=db,
        cfg=TaggingFacadeConfig(models_dir="/m", namespace="nom", version_tag_key="v"),
        pipeline=pipeline,
        config_service=MagicMock(),
    )

    with pytest.raises(LibraryOperationConflict) as refused:
        facade.clean_nom_tags()

    assert refused.value.scan_state == SCAN_IN_PROGRESS
    db.library.remove_unowned_namespace_tags.assert_not_called()


@pytest.mark.spec("20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest")
@pytest.mark.unit
@pytest.mark.proves('a record still in progress when a new scan starts is closed as error ("Scan interrupted")')
def test_a_scan_left_in_progress_by_a_restart_does_not_block_the_next_scan() -> None:
    """After a server restart a scan record left ``in_progress`` makes every new scan fail on the
    one-scan-in-progress constraint.
    """
    from types import SimpleNamespace

    pipeline = _pipeline(MagicMock())
    pipeline.db.library.get_scan.return_value = SimpleNamespace(status="in_progress")
    with (
        patch(f"{_MODULE}.scan_setup_workflow") as admit,
        patch(f"{_MODULE}.update_scan_progress") as progress,
        patch(f"{_MODULE}.get_libraries_in_axis_state", return_value=[LIBRARY]),
        patch(f"{_MODULE}.transition_pipeline_axis"),
        patch(f"{_MODULE}.bulk_transition_pipeline_axis", return_value=0),
    ):
        pipeline.recover_stale_states()
        assert progress.call_args.kwargs == {"status": "error", "scan_error": "Scan interrupted by server restart"}
        progress.reset_mock()

        pipeline.start_scan(LIBRARY, full=True)

    progress.assert_called_once_with(pipeline.db, LIBRARY, status="error", scan_error="Scan interrupted")
    admit.assert_called_once()


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.proves("No further item is started")
def test_a_stopped_format_conversion_ends_cancelled_and_starts_no_tag_write() -> None:
    """A conversion stopped after some files ends as cancelled, not complete; the converted files are left
    waiting for their tags to be written, and no tag write is started for them."""
    pipeline = _pipeline()
    stopped = ConversionResult(converted=2, cancelled=True)

    with (
        patch(f"{_MODULE}.get_pipeline_state", return_value=None),
        patch(f"{_MODULE}.convert_library_format_workflow", return_value=stopped),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch.object(pipeline, "_dispatch_write") as dispatch,
    ):
        task_id = pipeline.start_format_conversion(LIBRARY, MagicMock())
        pipeline.bts._tasks[task_id][0].join(5)

    assert pipeline.bts.get_task_status(task_id)["status"] == "cancelled"
    transition.assert_called_once_with(pipeline.db, LIBRARY, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
    dispatch.assert_not_called()


@pytest.mark.spec("20261222-091349-at-startup-a-library-whose-analysis-is-complete-but-which-is-not-calibra")
@pytest.mark.unit
@pytest.mark.proves("A restart during calibration therefore resumes it instead of waiting for new analysis to finish.")
def test_startup_resumes_calibration_only_for_analysed_uncalibrated_libraries() -> None:
    """A restart during Apply leaves the library not calibrated, so Apply has to be started again."""
    from nomarr.helpers.constants.pipeline_states import (
        CAL_NOT_CALIBRATED,
        CAL_STATE_FIELD,
        ML_COMPLETE,
        ML_STATE_FIELD,
    )

    analysing = Library(name="New", root_path="/new", library_uuid="22222222-2222-2222-2222-222222222222")
    states = {(ML_STATE_FIELD, ML_COMPLETE): [LIBRARY], (CAL_STATE_FIELD, CAL_NOT_CALIBRATED): [analysing, LIBRARY]}
    pipeline = _pipeline(MagicMock())
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state", side_effect=lambda _db, axis, state: states[(axis, state)]),
        patch.object(pipeline, "trigger_calibration") as trigger,
    ):
        assert pipeline.resume_owed_calibration() is True
        trigger.assert_called_once_with()

        states[(CAL_STATE_FIELD, CAL_NOT_CALIBRATED)] = [analysing]
        assert pipeline.resume_owed_calibration() is False
        trigger.assert_called_once_with()
