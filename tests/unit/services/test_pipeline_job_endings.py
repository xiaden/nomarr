"""However a library job ends, the library is left in a state the next step can start from."""

from __future__ import annotations

import threading
from dataclasses import replace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.constants.pipeline_states import (
    ML_COMPLETE,
    ML_STATE_FIELD,
    SCAN_IN_PROGRESS,
    SCAN_NOT_SCANNED,
    SCAN_STATE_FIELD,
    WRITE_COMPLETE,
    WRITE_IN_PROGRESS,
    WRITE_NOT_WRITTEN,
    WRITE_STATE_FIELD,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.format_conversion_dto import ConversionResult
from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.task_ids import CALIBRATION_APPLY_TASK_ID
from nomarr.services.background_tasks_svc import BackgroundTaskService
from nomarr.services.pipeline_svc import LibraryPipelineService, PipelineConfig

_MODULE = "nomarr.services.pipeline_svc"
LIBRARY = Library(name="Main", root_path="/music", library_uuid="11111111-1111-1111-1111-111111111111")
OTHER = Library(name="New", root_path="/new", library_uuid="22222222-2222-2222-2222-222222222222")


def _pipeline(bts: object | None = None) -> LibraryPipelineService:
    return LibraryPipelineService(
        db=MagicMock(),
        bts=bts or BackgroundTaskService(),  # type: ignore[arg-type]
        cfg=PipelineConfig(models_dir="/models"),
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


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("so does one that was let in but could not be started")
@pytest.mark.unit
def test_a_tag_write_refused_by_the_runner_gives_its_admission_back() -> None:
    """The earlier write published its end but its thread is still in the completion callback."""
    pipeline = _pipeline()
    axis = {"tag_write": WRITE_NOT_WRITTEN}
    in_callback, leave_callback = threading.Event(), threading.Event()

    def admit(_library: Library) -> None:
        if axis["tag_write"] == WRITE_IN_PROGRESS:
            raise LibraryOperationConflict("tag_write", scan_state="not_scanned", tag_write_state=WRITE_IN_PROGRESS)
        axis["tag_write"] = WRITE_IN_PROGRESS

    def transition(_db: object, _library: Library, _field: str, state: str) -> None:
        axis["tag_write"] = state

    def complete(library: Library, **_kwargs: object) -> None:
        transition(pipeline.db, library, WRITE_STATE_FIELD, WRITE_COMPLETE)  # published; the rescan hook follows
        in_callback.set()
        assert leave_callback.wait(5)

    pipeline.db.library.regions.admit_tag_write.side_effect = admit
    with (
        patch(f"{_MODULE}.reconcile_library_tags_workflow", return_value=MagicMock()),
        patch(f"{_MODULE}.transition_pipeline_axis", transition),
        patch.object(pipeline, "on_write_complete", complete),
    ):
        first = pipeline.start_write(LIBRARY)
        assert in_callback.wait(5)
        assert axis["tag_write"] == WRITE_COMPLETE

        with pytest.raises(ValueError, match="already running"):
            pipeline.start_write(LIBRARY)
        assert axis["tag_write"] == WRITE_NOT_WRITTEN  # the admission just taken was given back

        leave_callback.set()
        pipeline.bts._tasks[first][0].join(5)
        assert axis["tag_write"] == WRITE_NOT_WRITTEN  # the earlier job's end does not touch a later state

        second = pipeline.start_write(LIBRARY)
        pipeline.bts._tasks[second][0].join(5)

    assert axis["tag_write"] == WRITE_COMPLETE


@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("a finished or failed operation frees its place")
@pytest.mark.unit
@pytest.mark.parametrize("ending", ["nothing converted", "cancelled", "not started"])
def test_a_format_job_admitted_after_a_tag_write_ended_leaves_the_library_idle(ending: str) -> None:
    """The job read "writing" and the tag write ended before the job was let in: "writing" is not put back."""
    bts = MagicMock() if ending == "not started" else None
    pipeline = _pipeline(bts)
    if bts is not None:
        bts.get_task_status.return_value = None
        bts.start_task.side_effect = ValueError("refused")
    states = [WRITE_IN_PROGRESS]
    result = ConversionResult(cancelled=ending == "cancelled")

    with (
        patch(f"{_MODULE}.get_pipeline_state", return_value=MagicMock(tag_write_state=WRITE_IN_PROGRESS)),
        patch(f"{_MODULE}.convert_library_format_workflow", return_value=result),
        patch(f"{_MODULE}.transition_pipeline_axis", lambda *args: states.append(args[-1])),
    ):
        if ending == "not started":
            with pytest.raises(ValueError, match="refused"):
                pipeline.start_format_conversion(LIBRARY, MagicMock())
        else:
            task_id = pipeline.start_format_conversion(LIBRARY, MagicMock())
            pipeline.bts._tasks[task_id][0].join(5)

    assert states[-1] == WRITE_NOT_WRITTEN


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


def _songs_waiting(*passes: list[str]) -> MagicMock:
    """What each look at the one library finds waiting for moods; the last answer repeats."""
    answers = list(passes)
    return MagicMock(side_effect=lambda _db, _library: answers.pop(0) if len(answers) > 1 else answers[0])


@pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
@pytest.mark.proves("a step starts when the step before it is done, also after a restart")
@pytest.mark.unit
def test_songs_waiting_for_moods_get_them_before_any_tag_is_written() -> None:
    """Called when analysis finishes and at startup; the writes start when the mood update ends."""
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.list_all_libraries", return_value=[LIBRARY]),
        patch(f"{_MODULE}.get_uncalibrated_tagged_song_paths", _songs_waiting(["/music/a.flac"])),
        patch.object(pipeline, "_start_due_writes") as writes,
    ):
        assert pipeline.continue_pipeline() is True

        task = pipeline.bts.start_task.call_args.args[0]
        assert task.task_id == CALIBRATION_APPLY_TASK_ID
        writes.assert_not_called()
        task.on_complete(None)
        writes.assert_called_once_with()


@pytest.mark.spec("20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is")
@pytest.mark.proves("a step starts when the step before it is done")
@pytest.mark.unit
def test_with_no_song_waiting_the_tag_writes_start_at_once() -> None:
    pipeline = _pipeline(_running())
    disabled = replace(OTHER, is_enabled=False)
    asked: list[Library] = []
    with (
        patch(f"{_MODULE}.list_all_libraries", return_value=[LIBRARY, disabled]),
        patch(f"{_MODULE}.get_uncalibrated_tagged_song_paths", side_effect=lambda _db, lib: asked.append(lib) or []),
        patch.object(pipeline, "_start_due_writes") as writes,
    ):
        assert pipeline.continue_pipeline() is False

    assert asked == [LIBRARY]
    pipeline.bts.start_task.assert_not_called()
    writes.assert_called_once_with()


@pytest.mark.spec("20261225-230618-only-one-run-of-a-background-job-goes-on-at-a-time")
@pytest.mark.proves("only one run of it goes on at a time")
@pytest.mark.unit
def test_a_running_mood_update_is_not_started_twice_and_keeps_the_writes_waiting() -> None:
    pipeline = _pipeline(_running(CALIBRATION_APPLY_TASK_ID))
    with patch.object(pipeline, "_start_due_writes") as writes:
        assert pipeline.continue_pipeline() is True
        assert pipeline.start_calibration_apply() is False

    pipeline.bts.start_task.assert_not_called()
    writes.assert_not_called()


@pytest.mark.spec("20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-")
@pytest.mark.proves("only where the library's write mode allows it, and by itself only when automatic writing is on")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("auto_write", "mode", "state", "pending", "starts"),
    [
        (True, "full", WRITE_NOT_WRITTEN, 5, True),
        (True, "full", WRITE_COMPLETE, 5, True),  # tags changed after the last write
        (True, "full", WRITE_COMPLETE, 0, False),
        (True, "full", WRITE_IN_PROGRESS, 5, False),
        (True, "none", WRITE_NOT_WRITTEN, 5, False),
        (False, "full", WRITE_NOT_WRITTEN, 5, False),
    ],
)
def test_a_tag_write_starts_by_itself_only_where_it_may_and_has_something_to_do(
    auto_write: bool, mode: str, state: str, pending: int, starts: bool
) -> None:
    library = replace(LIBRARY, library_auto_write=auto_write, file_write_mode=mode)  # type: ignore[arg-type]
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.get_libraries_in_axis_state", return_value=[library]) as analysed,
        patch(f"{_MODULE}.get_pipeline_state", return_value=MagicMock(tag_write_state=state)),
        patch(f"{_MODULE}.count_files_needing_reconciliation", return_value=pending),
        patch.object(pipeline, "_dispatch_write") as dispatch,
    ):
        pipeline._start_due_writes()

    analysed.assert_called_once_with(pipeline.db, ML_STATE_FIELD, ML_COMPLETE)
    assert dispatch.called is starts


@pytest.mark.spec("20261225-230718-changing-a-library-s-write-mode-is-confirmed-first")
@pytest.mark.proves("With automatic writing on, a confirmed change starts writing what waits at once.")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("auto_write", "mode", "ml_state", "write_state", "pending", "starts"),
    [
        (True, "full", ML_COMPLETE, WRITE_NOT_WRITTEN, 5, True),
        (True, "minimal", ML_COMPLETE, WRITE_COMPLETE, 5, True),
        (True, "full", ML_COMPLETE, WRITE_COMPLETE, 0, False),
        (True, "full", ML_COMPLETE, WRITE_IN_PROGRESS, 5, False),
        (True, "none", ML_COMPLETE, WRITE_NOT_WRITTEN, 5, False),
        (False, "full", ML_COMPLETE, WRITE_NOT_WRITTEN, 5, False),
        (True, "full", "in_progress", WRITE_NOT_WRITTEN, 5, False),
    ],
)
def test_a_changed_write_mode_starts_the_due_write_of_that_library(
    auto_write: bool, mode: str, ml_state: str, write_state: str, pending: int, starts: bool
) -> None:
    """The mode is read afresh from the database, not taken from the caller's copy."""
    stale = replace(LIBRARY, library_auto_write=True, file_write_mode="none")
    fresh = replace(LIBRARY, library_auto_write=auto_write, file_write_mode=mode)  # type: ignore[arg-type]
    pipeline = _pipeline(_running())
    state = MagicMock(tag_write_state=write_state, ml_state=ml_state)
    with (
        patch(f"{_MODULE}.get_library_record", return_value=fresh),
        patch(f"{_MODULE}.get_pipeline_state", return_value=state),
        patch(f"{_MODULE}.count_files_needing_reconciliation", return_value=pending),
        patch.object(pipeline, "_dispatch_write") as dispatch,
    ):
        pipeline.start_due_write(stale)

    assert dispatch.called is starts
    if starts:
        dispatch.assert_called_once_with(fresh)


@pytest.mark.spec("20261225-230658-every-analysed-song-is-decided-again-when-moods-are-decided-differently")
@pytest.mark.proves("songs analysed meanwhile are included")
@pytest.mark.unit
def test_songs_that_start_waiting_during_a_mood_update_are_part_of_it() -> None:
    pipeline = _pipeline(_running())
    given: list[list[str]] = []

    def apply(*, paths: list[str], **_: object) -> ApplyCalibrationResult:
        given.append(paths)
        return ApplyCalibrationResult(processed=len(paths), failed=0, total=len(paths), message="")

    with (
        patch(f"{_MODULE}.get_mood_value_counts", return_value={}),
        patch(f"{_MODULE}.list_all_libraries", return_value=[LIBRARY]),
        patch(f"{_MODULE}.get_uncalibrated_tagged_song_paths", _songs_waiting(["a", "b"], ["late"], [])),
        patch(f"{_MODULE}.apply_calibration_wf", side_effect=apply),
    ):
        pipeline._run_calibration_apply(threading.Event())

    assert given == [["a", "b"], ["late"]]


@pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
@pytest.mark.proves(
    "A song that cannot be decided stays waiting, and Home shows that with the reason; the run is not repeated by itself."
)
@pytest.mark.unit
def test_songs_that_cannot_be_decided_are_shown_and_the_run_ends() -> None:
    pipeline = _pipeline(_running())
    result = ApplyCalibrationResult(processed=3, failed=4, total=7, message="")
    with (
        patch(f"{_MODULE}.get_mood_value_counts", return_value={}),
        patch(f"{_MODULE}.list_all_libraries", return_value=[LIBRARY]),
        patch(f"{_MODULE}.get_uncalibrated_tagged_song_paths", return_value=["a", "b", "c", "d"]),
        patch(f"{_MODULE}.apply_calibration_wf", return_value=result) as apply,
    ):
        pipeline._run_calibration_apply(threading.Event())

    apply.assert_called_once()
    with patch(f"{_MODULE}.list_all_libraries", return_value=[]):
        assert pipeline.snapshot()["calibration"]["error"].startswith("4 songs could not be given their moods")


@pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
@pytest.mark.proves("Home shows that with the reason")
@pytest.mark.unit
def test_a_mood_update_that_raises_shows_as_failed_without_the_exceptions_text() -> None:
    pipeline = _pipeline(_running())
    with (
        patch(f"{_MODULE}.get_mood_value_counts", return_value={}),
        patch(f"{_MODULE}.list_all_libraries", return_value=[]),
        patch(f"{_MODULE}.apply_calibration_wf", side_effect=RuntimeError("share unmounted")),
        pytest.raises(RuntimeError),
    ):
        pipeline._run_calibration_apply(threading.Event())

    with patch(f"{_MODULE}.list_all_libraries", return_value=[]):
        shown = pipeline.snapshot()["calibration"]["error"]
    assert shown
    assert "share unmounted" not in shown  # the text of the exception stays in the log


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


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves("the visible text never contains file paths")
@pytest.mark.unit
def test_a_failed_format_job_shows_no_exception_text() -> None:
    from nomarr.services.pipeline_svc import _JobProgress

    pipeline = _pipeline()
    job = pipeline._conversions[LIBRARY.library_uuid or ""] = _JobProgress()
    job.error = OSError("[Errno 5] /music/Band/secret.flac")

    shown = pipeline.get_format_conversion_status(LIBRARY)["error"]

    assert shown == "an unexpected error stopped it; the log says why"
