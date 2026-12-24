"""A head's calibrated score becomes a tag; a raw, uncalibrated one never does."""

from __future__ import annotations

import pytest

from nomarr.components.tagging.tagging_reconstruction_comp import (
    head_scores_from_outputs,
    reconstruct_head_outputs_from_streams,
)
from nomarr.helpers.dataclasses.head_thresholds_dataclass import HeadThresholds
from nomarr.helpers.dto.ml_dto import LoadedOutputStream
from nomarr.helpers.dto.ml_head_dto import HeadInfo

_STEM = "mood_happy-msd-musicnn-1"
_HAPPY = f"nom:Happy_musicnn_{_STEM}"
_NOT_HAPPY = f"nom:Not happy_musicnn_{_STEM}"


def _head() -> HeadInfo:
    """The registered head as ``discover_heads`` builds it: named by its stem, labelled from ``ml_model_outputs``."""
    return HeadInfo(
        name=_STEM,
        labels=["Happy", "Not happy"],
        backbone="musicnn",
        head_type="softmax",
        model_stem=_STEM,
        model_path="/models/happy.onnx",
        embedding_graph="musicnn.pb",
    )


def _streams() -> list[LoadedOutputStream]:
    return [
        LoadedOutputStream(head_name=_STEM, output_id=f"out-{i}", output_index=i, label=label, values=[v] * 4)
        for i, (label, v) in enumerate([("Happy", 0.6), ("Not happy", 0.4)])
    ]


def _scores(calibrations: dict[tuple[str, str], dict[str, object]]) -> dict[str, str]:
    outputs = reconstruct_head_outputs_from_streams(
        _streams(),
        [_head()],
        calibrations=calibrations,
        head_thresholds={_STEM: HeadThresholds(loose=0.01, regular=0.02, strict=0.03)},
    )
    return {score.name: score.value for score in head_scores_from_outputs(outputs)}


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
@pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
@pytest.mark.unit
@pytest.mark.proves("A calibrated score is (score - p5) / (p95 - p5) clamped to 0..1")
def test_a_calibrated_output_becomes_a_score_tag_under_its_versioned_key_with_the_rescaled_value() -> None:
    scores = _scores({(_STEM, "Happy"): {"p5": 0.5, "p95": 0.7, "calibration_def_hash": "h"}})
    assert set(scores) == {_HAPPY}
    assert float(scores[_HAPPY]) == pytest.approx(0.5)  # (0.6 - 0.5) / (0.7 - 0.5), not the raw 0.6


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
@pytest.mark.unit
@pytest.mark.proves("An output with no calibration has no score tag, so raw model output never reaches a file.")
def test_an_output_without_calibration_gets_no_score_tag_and_a_head_without_any_gets_none() -> None:
    assert _scores({}) == {}
    both = _scores(
        {
            (_STEM, "Happy"): {"p5": 0.0, "p95": 1.0, "calibration_def_hash": "a"},
            (_STEM, "Not happy"): {"p5": 0.0, "p95": 1.0, "calibration_def_hash": "b"},
        }
    )
    assert set(both) == {_HAPPY, _NOT_HAPPY}
