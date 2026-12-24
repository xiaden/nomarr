"""However a library job ends, the library is left in a state the next step can start from."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.helpers.constants.pipeline_states import (
    CAL_COMPLETE,
    CAL_IN_PROGRESS,
    CAL_NOT_CALIBRATED,
    CAL_STATE_FIELD,
    ML_COMPLETE,
    ML_STATE_FIELD,
    SCAN_IN_PROGRESS,
    SCAN_NOT_SCANNED,
    SCAN_STATE_FIELD,
    WRITE_NOT_WRITTEN,
    WRITE_STATE_FIELD,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
from nomarr.helpers.task_ids import CALIBRATION_APPLY_TASK_ID, CALIBRATION_GENERATE_TASK_ID
from nomarr.services.background_tasks_svc import BackgroundTaskService
from nomarr.services.pipeline_svc import LibraryPipelineService, PipelineConfig

_MODULE = "nomarr.services.pipeline_svc"
LIBRARY = Library(name="Main", root_path="/music", library_uuid="11111111-1111-1111-1111-111111111111")
OTHER = Library(name="New", root_path="/new", library_uuid="22222222-2222-2222-2222-222222222222")


def _pipeline(bts: object | None = None) -> LibraryPipelineService:
    return LibraryPipelineService(
        db=MagicMock(),
        bts=bts or BackgroundTaskService(),  # type: ignore[arg-type]
        cfg=PipelineConfig(models_dir="/models", namespace="nom", version_tag_key="nom:version", tagger_version="t"),
    )


def _running(*task_ids: str) -> MagicMock:
    bts = MagicMock()
    bts.get_task_status.side_effect = lambda task_id: {"status": "running"} if task_id in task_ids else None
    return bts


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("a finished or failed operation frees its place")
@pytest.mark.unit
@pytest.mark.filterwarnings(
    "ignore::pytest.PytestUnhandledThreadExceptionWarning"
)  # the task runner re-raises by design
def test_a_tag_write_that_raises_gives_the_library_back() -> None:
    """The task runner skips on_complete on an error, so the job itself releases its admission."""
    pipeline = _pipeline()
    with (
        patch(f"{_MODULE}.reconcile_library_tags_workflow", side_effect=LookupError("library gone")),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
    ):
        task_id = pipeline.start_write(LIBRARY)
        pipeline.bts._tasks[task_id][0].join(5)

    transition.assert_called_once_with(pipeline.db, LIBRARY, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
    assert pipeline.bts.get_task_status(task_id)["status"] == "error"  # type: ignore[index]


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves(
    "A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start."
)
@pytest.mark.unit
def test_repair_tags_closes_an_interrupted_scan_record_before_admitting() -> None:
    """A crashed scan's in-progress record would otherwise break the new scan's insert."""
    pipeline = _pipeline(_running())
    pipeline.db.library.get_scan.return_value = MagicMock(status="in_progress")
    order = MagicMock()
    with (
        patch(f"{_MODULE}.get_pipeline_state", return_value=MagicMock(scan_state=SCAN_NOT_SCANNED)),
        patch(f"{_MODULE}.update_scan_progress", order.close),
        patch(f"{_MODULE}.scan_setup_workflow", order.admit),
        patch(f"{_MODULE}.bulk_set_not_hydrated", return_value=3),
        patch.object(pipeline, "_dispatch_scan", return_value=MagicMock()),
    ):
        pipeline.repair_tags(LIBRARY)

    assert [c[0] for c in order.mock_calls] == ["close", "admit"]
    assert order.close.call_args.kwargs["status"] == "error"


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves("A library reads as scanning only while a scan is alive.")
@pytest.mark.unit
def test_a_scanning_library_with_no_scan_job_is_released_before_the_next_scan() -> None:
    """Scan admission now refuses a library that is scanning, so a dead scan must be released first."""
    pipeline = _pipeline(_running())
    pipeline.db.library.get_scan.return_value = None
    with (
        patch(f"{_MODULE}.get_pipeline_state", return_value=MagicMock(scan_state=SCAN_IN_PROGRESS)),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch(f"{_MODULE}.scan_setup_workflow"),
        patch.object(pipeline, "_dispatch_scan", return_value=MagicMock()),
    ):
        pipeline.start_scan(LIBRARY)

    transition.assert_called_once_with(pipeline.db, LIBRARY, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves("A library reads as scanning only while a scan is alive.")
@pytest.mark.unit
def test_a_running_scan_is_left_alone_by_the_orphan_check() -> None:
    pipeline = _pipeline(_running("library:Main:scan"))
    with (
        patch(f"{_MODULE}.library_task_id", return_value="library:Main:scan"),
        patch(f"{_MODULE}.get_pipeline_state") as state,
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
    ):
        pipeline._close_orphaned_scan(LIBRARY)

    state.assert_not_called()
    transition.assert_not_called()


@pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
@pytest.mark.proves("a step starts when the step before it is done")
@pytest.mark.unit
def test_calibration_claims_only_libraries_whose_analysis_is_complete() -> None:
    pipeline = _pipeline(_running())
    pipeline.db.ml.list_calibration_states.return_value = [object()]
    states = {(ML_STATE_FIELD, ML_COMPLETE): [LIBRARY], (CAL_STATE_FIELD, CAL_NOT_CALIBRATED): [OTHER, LIBRARY]}
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state", side_effect=lambda _db, axis, state: states[(axis, state)]),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch.object(pipeline, "_start_calibration_apply") as start,
    ):
        pipeline.trigger_calibration()

    transition.assert_called_once_with(pipeline.db, LIBRARY, CAL_STATE_FIELD, CAL_IN_PROGRESS)
    start.assert_called_once_with()


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves("A library counts as calibrated only when none of its analysed songs waits for calibration")
@pytest.mark.unit
@pytest.mark.parametrize("task_id", [CALIBRATION_APPLY_TASK_ID, CALIBRATION_GENERATE_TASK_ID])
def test_a_trigger_during_a_calibration_job_leaves_the_library_not_calibrated(task_id: str) -> None:
    """A library analysed mid-run is not in that run's songs, so it must not be marked as part of it."""
    pipeline = _pipeline(_running(task_id))
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state") as libraries,
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch.object(pipeline, "_start_calibration_apply") as start,
    ):
        pipeline.trigger_calibration()

    libraries.assert_not_called()
    transition.assert_not_called()
    start.assert_not_called()


@pytest.mark.spec("20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time")
@pytest.mark.proves("Starting calibration generation is refused while generation or apply is running.")
@pytest.mark.unit
def test_apply_and_generation_never_run_together() -> None:
    assert _pipeline(_running(CALIBRATION_APPLY_TASK_ID)).start_calibration_generation() is False
    assert _pipeline(_running(CALIBRATION_GENERATE_TASK_ID)).start_calibration_apply() is False


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves("A library counts as calibrated only when none of its analysed songs waits for calibration")
@pytest.mark.unit
def test_apply_marks_only_libraries_with_no_waiting_songs_as_calibrated() -> None:
    pipeline = _pipeline(_running())
    counts = {LIBRARY.library_uuid: 0, OTHER.library_uuid: 4}
    with (
        patch(
            f"{_MODULE}.get_libraries_in_axis_state",
            side_effect=lambda _db, _axis, state: [LIBRARY, OTHER] if state == CAL_IN_PROGRESS else [],
        ),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch(f"{_MODULE}.count_uncalibrated_tagged_songs", side_effect=lambda _db, lib: counts[lib.library_uuid]),
        patch.object(pipeline, "_rerun_apply_for_new_libraries") as rerun,
    ):
        pipeline.on_apply_complete(ApplyCalibrationResult(processed=3, failed=4, total=7, message=""))

    assert transition.call_args_list == [
        call(pipeline.db, LIBRARY, CAL_STATE_FIELD, CAL_COMPLETE),
        call(pipeline.db, OTHER, CAL_STATE_FIELD, CAL_NOT_CALIBRATED),
    ]
    rerun.assert_not_called()  # failed songs are retried by the next trigger, not by an immediate loop


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves("A calibration ends applied to every waiting song, or is shown as failed")
@pytest.mark.unit
@pytest.mark.parametrize(("processed", "reruns"), [(3, 1), (0, 0)])
def test_songs_analysed_during_apply_get_another_run_unless_the_last_one_did_nothing(
    processed: int, reruns: int
) -> None:
    """New songs in the library being applied are picked up; a library no run touches must not loop."""
    pipeline = _pipeline(_running())
    with (
        patch(
            f"{_MODULE}.get_libraries_in_axis_state",
            side_effect=lambda _db, _axis, state: [LIBRARY] if state == CAL_IN_PROGRESS else [],
        ),
        patch(f"{_MODULE}.transition_pipeline_axis"),
        patch(f"{_MODULE}.count_uncalibrated_tagged_songs", return_value=2),
        patch.object(pipeline, "_rerun_apply_for_new_libraries") as rerun,
    ):
        pipeline.on_apply_complete(ApplyCalibrationResult(processed=processed, failed=0, total=processed, message=""))

    assert rerun.call_count == reruns


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves("A calibration ends applied to every waiting song, or is shown as failed")
@pytest.mark.unit
def test_libraries_analysed_during_apply_get_their_own_run_afterwards() -> None:
    pipeline = _pipeline(_running())
    states = {
        (CAL_STATE_FIELD, CAL_IN_PROGRESS): [LIBRARY],
        (CAL_STATE_FIELD, CAL_COMPLETE): [],
        (CAL_STATE_FIELD, CAL_NOT_CALIBRATED): [OTHER],
        (ML_STATE_FIELD, ML_COMPLETE): [LIBRARY, OTHER],
    }
    triggered = threading.Event()
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state", side_effect=lambda _db, axis, state: states[(axis, state)]),
        patch(f"{_MODULE}.transition_pipeline_axis"),
        patch(f"{_MODULE}.count_uncalibrated_tagged_songs", return_value=0),
        patch(f"{_MODULE}.get_library_record", return_value=None),
        patch.object(pipeline, "trigger_calibration", side_effect=triggered.set),
    ):
        pipeline.on_apply_complete(ApplyCalibrationResult(processed=1, failed=0, total=1, message=""))
        assert triggered.wait(5)


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves(
    "A calibration that fails, or yields nothing, hands its libraries back as not calibrated, applies nothing"
)
@pytest.mark.unit
@pytest.mark.parametrize(
    "result",
    [
        None,
        {"heads_failed": 1, "heads_success": 4},
        {"heads_failed": 0, "heads_success": 0},  # no heads found
    ],
)
def test_a_generation_that_did_not_produce_calibration_releases_its_libraries_and_applies_nothing(
    result: dict[str, int] | None,
) -> None:
    pipeline = _pipeline(_running())
    pipeline._generation.result = result
    with (
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as bulk,
        patch.object(pipeline, "_start_calibration_apply") as start,
    ):
        pipeline._on_calibration_generated()

    bulk.assert_called_once_with(pipeline.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
    start.assert_not_called()
    with patch(f"{_MODULE}.list_all_libraries", return_value=[]):
        assert "scores" in pipeline.snapshot()["calibration"]["error"]  # what Home shows as the reason


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves("A library counts as calibrated only when none of its analysed songs waits for calibration")
@pytest.mark.unit
def test_a_good_generation_starts_apply_and_leaves_the_libraries_calibrating() -> None:
    """Calibrated is set when apply finishes, so a restart or failure during apply still resumes."""
    pipeline = _pipeline(_running())
    pipeline._generation.result = {"heads_failed": 0, "heads_success": 4}
    with (
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as bulk,
        patch.object(pipeline, "_start_calibration_apply", return_value=True) as start,
    ):
        pipeline._on_calibration_generated()

    bulk.assert_not_called()
    start.assert_called_once_with()


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves(
    "A calibration that fails, or yields nothing, hands its libraries back as not calibrated, applies nothing"
)
@pytest.mark.proves("and Home shows it as failed with the reason")
@pytest.mark.unit
def test_a_generation_that_raises_releases_its_libraries_and_shows_as_failed() -> None:
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.generate_histogram_calibration_wf", side_effect=RuntimeError("db dropped")),
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as bulk,
        pytest.raises(RuntimeError),
    ):
        pipeline._run_calibration_generation(threading.Event())

    bulk.assert_called_once_with(pipeline.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
    with patch(f"{_MODULE}.list_all_libraries", return_value=[]):
        shown = pipeline.snapshot()["calibration"]["error"]
    assert shown
    assert "db dropped" not in shown  # the text of the exception stays in the log


@pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
@pytest.mark.proves(
    "A calibration that fails, or yields nothing, hands its libraries back as not calibrated, applies nothing"
)
@pytest.mark.proves("and Home shows it as failed with the reason")
@pytest.mark.unit
def test_an_apply_that_raises_releases_its_libraries_and_shows_as_failed() -> None:
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.get_mood_value_counts", return_value={}),
        patch(f"{_MODULE}.list_all_libraries", return_value=[]),
        patch(f"{_MODULE}.apply_calibration_wf", side_effect=RuntimeError("share unmounted")),
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as bulk,
        pytest.raises(RuntimeError),
    ):
        pipeline._run_calibration_apply(threading.Event())

    bulk.assert_called_once_with(pipeline.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
    with patch(f"{_MODULE}.list_all_libraries", return_value=[]):
        shown = pipeline.snapshot()["calibration"]["error"]
    assert shown
    assert "share unmounted" not in shown  # the text of the exception stays in the log


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.proves("A stop request ends a background job in the terminal state cancelled, not complete.")
@pytest.mark.unit
def test_a_cancelled_generation_is_not_reported_as_completed() -> None:
    pipeline = _pipeline(_running())
    pipeline._generation.result = {"cancelled": True}
    with (
        patch(f"{_MODULE}.discover_heads_no_db", return_value=[]),
        patch(f"{_MODULE}.count_recent_calibration_states", return_value=0),
        patch(f"{_MODULE}.get_latest_calibration_state_updated_at", return_value=None),
    ):
        assert pipeline.get_calibration_generation_status()["completed"] is False


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves(
    "A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start."
)
@pytest.mark.unit
def test_a_stalled_scan_is_stopped_and_its_record_closed_as_error() -> None:
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state", return_value=[LIBRARY]),
        patch(f"{_MODULE}.is_scan_stale", return_value=True),
        patch(f"{_MODULE}.transition_pipeline_axis") as transition,
        patch(f"{_MODULE}.update_scan_progress") as progress,
    ):
        assert pipeline.recover_stale_heartbeats() == 1

    pipeline.bts.cancel_task.assert_called_once()
    transition.assert_called_once_with(pipeline.db, LIBRARY, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)
    progress.assert_called_once()
