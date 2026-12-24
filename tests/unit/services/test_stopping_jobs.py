"""Every background job stops when asked, after the unit of work in hand, and leaves its data consistent."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.constants.pipeline_states import CAL_COMPLETE, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
from nomarr.helpers.exceptions import TaskCancelledError
from nomarr.helpers.task_ids import CALIBRATION_APPLY_TASK_ID
from nomarr.services.pipeline_svc import LibraryPipelineService, PipelineConfig

if TYPE_CHECKING:
    from pathlib import Path

_MODULE = "nomarr.services.pipeline_svc"
LIBRARY = Library(name="Main", root_path="/music", library_uuid="11111111-1111-1111-1111-111111111111")


def _pipeline(bts: object) -> LibraryPipelineService:
    return LibraryPipelineService(
        db=MagicMock(),
        bts=bts,  # type: ignore[arg-type]
        cfg=PipelineConfig(models_dir="/models", namespace="nom", version_tag_key="nom:version", tagger_version="t"),
        config_service=MagicMock(),
    )


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.proves("Every background job stops when asked; a job that cannot be stopped is a bug.")
def test_a_calibration_job_that_does_not_stop_in_time_is_reported() -> None:
    """See the record this names."""
    bts = MagicMock()
    bts.cancel_and_join.side_effect = lambda task_id, _timeout: task_id != CALIBRATION_APPLY_TASK_ID
    pipeline = _pipeline(bts)
    with (
        patch(f"{_MODULE}.list_all_libraries", return_value=[LIBRARY]),
        pytest.raises(RuntimeError, match="calibration apply is still running"),
    ):
        pipeline.stop_all_jobs(1.0)


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.proves("A stop request ends a background job in the terminal state cancelled, not complete.")
def test_a_stopped_calibration_apply_ends_cancelled_and_leaves_its_libraries_not_calibrated() -> None:
    """See the record this names."""
    pipeline = _pipeline(MagicMock())
    stopped = ApplyCalibrationResult(processed=1, failed=0, total=3, message="", cancelled=True)
    with (
        patch(f"{_MODULE}.list_all_libraries", return_value=[]),
        patch(f"{_MODULE}.get_mood_value_counts", return_value={}),
        patch(f"{_MODULE}.apply_calibration_wf", return_value=stopped),
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as transition,
        pytest.raises(TaskCancelledError),
    ):
        pipeline._run_calibration_apply(threading.Event())

    moved = {(call.args[2], call.args[3]) for call in transition.call_args_list}
    assert moved == {(CAL_IN_PROGRESS, CAL_NOT_CALIBRATED), (CAL_COMPLETE, CAL_NOT_CALIBRATED)}
    assert pipeline.get_calibration_apply_status()["error"] is None


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.proves("the job's completion hook does not run")
def test_a_stopped_calibration_generation_ends_cancelled_and_starts_no_apply() -> None:
    """See the record this names."""
    pipeline = _pipeline(MagicMock())
    with (
        patch(f"{_MODULE}.generate_histogram_calibration_wf", return_value={"cancelled": True, "heads_failed": 0}),
        patch(f"{_MODULE}.bulk_transition_pipeline_axis") as transition,
        patch.object(pipeline, "start_calibration_apply") as start_apply,
        pytest.raises(TaskCancelledError),
    ):
        pipeline._run_calibration_generation(threading.Event())

    transition.assert_called_once()
    assert transition.call_args.args[2:] == (CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
    start_apply.assert_not_called()


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
@pytest.mark.proves(
    "nothing computed from the removed songs (indexes, calibration, remembered verdicts or job results) is served afterwards."
)
def test_discarding_the_indexes_deletes_only_their_own_cache_files(tmp_path: Path) -> None:
    """See the record this names."""
    from nomarr.services.section_index_svc import SectionIndexService
    from nomarr.services.sound_neighbour_svc import SoundNeighbourService

    own = [
        "sections-effnet-0.60.npz",
        "moods-musicnn-0.55.npz",
        "mood-subspace-musicnn.npz",
        "sound-neighbours-effnet.npz",
    ]
    for name in own:
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "playback").mkdir()
    (tmp_path / "playback" / "song.opus").write_bytes(b"x")

    SectionIndexService(db=MagicMock(), bts=MagicMock(), cache_dir=tmp_path).discard()
    SoundNeighbourService(db=MagicMock(), bts=MagicMock(), cache_dir=tmp_path, backbone=lambda: "effnet").discard()

    assert sorted(path.name for path in tmp_path.iterdir()) == ["playback"]
    assert (tmp_path / "playback" / "song.opus").exists()


@pytest.mark.spec("20261224-111040-a-paused-background-worker-claims-nothing-until-it-is-resumed")
@pytest.mark.proves(
    "A background worker that is paused finishes the song in hand, claims nothing more while it is paused, and goes on when it is resumed."
)
@pytest.mark.unit
def test_the_tag_reader_pauses_after_the_song_in_hand_and_resumes() -> None:
    """See the record this names."""
    from nomarr.services.workers import tag_extraction_worker as module

    in_hand = threading.Event()
    release = threading.Event()
    claimed: list[int] = []

    def claim(_db: object, _worker_id: str) -> object | None:
        claimed.append(1)
        return object() if len(claimed) == 1 else None

    def extract(_db: object, _song: object) -> object:
        in_hand.set()
        release.wait(5)
        return object()

    with (
        patch.object(module, "discover_and_claim_file_for_tags", side_effect=claim),
        patch.object(module, "_extract_hydrate_input", side_effect=extract),
        patch.object(module, "_hydrate_batch", return_value=1),
        patch.object(module, "release_claims_for_worker"),
        patch.object(module, "IDLE_SLEEP_S", 0.01),
    ):
        worker = module.TagExtractionWorker(db=MagicMock())
        worker.start()
        try:
            assert in_hand.wait(5)
            assert worker.pause(0.05) is False  # the song in hand is not done yet
            release.set()
            assert worker.pause(5) is True
            claims_while_paused = len(claimed)
            threading.Event().wait(0.1)
            assert len(claimed) == claims_while_paused  # nothing claimed while paused
            worker.resume()
            threading.Event().wait(0.1)
            assert len(claimed) > claims_while_paused
        finally:
            worker.stop()
            worker.join(5)
