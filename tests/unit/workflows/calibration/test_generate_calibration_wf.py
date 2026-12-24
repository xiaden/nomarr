"""Tests for the histogram calibration generation workflow.

Pins the generation contract: the stored global version is
``current_calibration_version`` (all calibration states plus the head-share
inputs), and ``save_calibration_state`` is called with the model_id keyword.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.workflows.calibration.generate_calibration_wf import generate_histogram_calibration_wf

_WF = "nomarr.workflows.calibration.generate_calibration_wf"


def _head(name: str = "mood", labels: list[str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(name=name, labels=labels or ["happy"], model_path="/models/m.onnx")


@pytest.mark.unit
@pytest.mark.mocked
class TestGenerateHistogramCalibration:
    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    def test_stores_the_current_calibration_version(self) -> None:
        db = MagicMock()
        model_doc = MagicMock()
        model_doc.id = "model-1"
        db.ml.get_model_by_path.return_value = model_doc

        with (
            patch(f"{_WF}.discover_heads", return_value=[_head()]),
            patch(f"{_WF}.normalize_tag_label", side_effect=lambda label: label),
            patch(
                f"{_WF}.generate_calibration_from_histogram",
                return_value={"p5": 0.1, "p95": 0.9, "n": 12, "underflow_count": 1, "overflow_count": 2},
            ),
            patch(f"{_WF}.compute_calibration_def_hash", return_value="hash-1"),
            patch(f"{_WF}.save_calibration_state"),
            patch(f"{_WF}.current_calibration_version", return_value="gv-1") as mock_version,
            patch(f"{_WF}.set_calibration_version"),
            patch(f"{_WF}.set_calibration_last_run"),
        ):
            result = generate_histogram_calibration_wf(db, "/models")

        # The stored version is the one songs are compared against (states and share inputs).
        mock_version.assert_called_once_with(db)
        assert result["global_version"] == "gv-1"
        assert result["heads_success"] == 1

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    def test_saves_state_with_model_id_keyword(self) -> None:
        db = MagicMock()
        model_doc = MagicMock()
        model_doc.id = "model-1"
        db.ml.get_model_by_path.return_value = model_doc

        with (
            patch(f"{_WF}.discover_heads", return_value=[_head(name="mood", labels=["happy", "sad"])]),
            patch(f"{_WF}.normalize_tag_label", side_effect=lambda label: label),
            patch(
                f"{_WF}.generate_calibration_from_histogram",
                return_value={"p5": 0.1, "p95": 0.9, "n": 12, "underflow_count": 1, "overflow_count": 2},
            ),
            patch(f"{_WF}.compute_calibration_def_hash", return_value="hash-1"),
            patch(f"{_WF}.save_calibration_state") as mock_save,
            patch(f"{_WF}.current_calibration_version", return_value="gv-1"),
            patch(f"{_WF}.set_calibration_version"),
            patch(f"{_WF}.set_calibration_last_run"),
        ):
            result = generate_histogram_calibration_wf(db, "/models")

        assert result["heads_success"] == 2
        mock_save.assert_any_call(
            db,
            model_id="model-1",
            head_name="mood",
            label="happy",
            calibration_def_hash="hash-1",
            histogram_spec={"lo": 0.0, "hi": 1.0, "bins": 10000, "bin_width": 0.0001},
            p5=0.1,
            p95=0.9,
            sample_count=12,
            underflow_count=1,
            overflow_count=2,
            histogram_bins=None,
        )


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize(("previous", "requeued"), [("gv-old", True), ("gv-1", False)])
def test_changed_calibration_requeues_songs_for_apply(previous: str, requeued: bool) -> None:
    """A new global version sends calibrated songs back to not_calibrated so apply re-decides them; an
    unchanged version leaves them.
    """
    db = MagicMock()
    db.ml.get_model_by_path.return_value = MagicMock(id="model-1")
    with (
        patch(f"{_WF}.discover_heads", return_value=[_head(labels=["happy", "not_happy"])]),
        patch(f"{_WF}.generate_calibration_from_histogram", return_value={"p5": 0.1, "p95": 0.9, "n": 12}) as gen,
        patch(f"{_WF}.compute_calibration_def_hash", return_value="hash-1"),
        patch(f"{_WF}.save_calibration_state"),
        patch(f"{_WF}.current_calibration_version", return_value="gv-1"),
        patch(f"{_WF}.get_calibration_version", return_value=previous),
        patch(f"{_WF}.set_calibration_version"),
        patch(f"{_WF}.set_calibration_last_run"),
        patch(f"{_WF}.bulk_set_not_calibrated", return_value=60) as requeue,
    ):
        generate_histogram_calibration_wf(db, "/models")

    assert requeue.called is requeued
    # Each label is measured from the head output at its own index (labels can repeat across heads).
    assert [call.kwargs["output_index"] for call in gen.call_args_list] == [0, 1]


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.proves("No further item is started")
def test_a_stopped_generation_starts_no_further_head_and_keeps_the_ones_done() -> None:
    """See the record this names."""
    import threading

    db = MagicMock()
    db.ml.get_model_by_path.return_value = MagicMock(id="model-1")
    stop_event = threading.Event()

    def generate(**kwargs: object) -> dict[str, float]:
        stop_event.set()  # the stop arrives while the first head is being measured
        return {"p5": 0.1, "p95": 0.9, "n": 12, "underflow_count": 0, "overflow_count": 0}

    with (
        patch(f"{_WF}.discover_heads", return_value=[_head(name="first"), _head(name="second")]),
        patch(f"{_WF}.generate_calibration_from_histogram", side_effect=generate),
        patch(f"{_WF}.compute_calibration_def_hash", return_value="hash-1"),
        patch(f"{_WF}.save_calibration_state") as save,
        patch(f"{_WF}.current_calibration_version", return_value="gv-1"),
        patch(f"{_WF}.get_calibration_version", return_value="gv-1"),
        patch(f"{_WF}.set_calibration_version") as set_version,
        patch(f"{_WF}.set_calibration_last_run"),
    ):
        result = generate_histogram_calibration_wf(db, "/models", stop_event=stop_event)

    assert result["cancelled"] is True
    assert [call.kwargs["head_name"] for call in save.call_args_list] == ["first"]
    set_version.assert_called_once()  # the version reflects the head already saved
