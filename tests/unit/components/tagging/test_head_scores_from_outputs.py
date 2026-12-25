"""A head's calibrated score becomes a tag; a raw, uncalibrated one never does."""

from __future__ import annotations

import pytest

from nomarr.components.ml.calibration.ml_calibration_comp import SHIPPED_CALIBRATION
from nomarr.components.tagging.tagging_reconstruction_comp import decide_song_moods
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs
from nomarr.helpers.dto.ml_dto import LoadedOutputStream
from nomarr.helpers.dto.ml_head_dto import HeadInfo

_STEM = "mood_happy-msd-musicnn-1"
_HAPPY = f"nom:Happy_musicnn_{_STEM}"
_NOT_HAPPY = f"nom:Not happy_musicnn_{_STEM}"


def _head(stem: str = _STEM) -> HeadInfo:
    """The registered head as ``discover_heads`` builds it: named by its stem, labelled from ``ml_model_outputs``."""
    return HeadInfo(
        name=stem,
        labels=["Happy", "Not happy"],
        backbone="musicnn",
        head_type="softmax",
        model_stem=stem,
        model_path="/models/happy.onnx",
        embedding_graph="musicnn.pb",
    )


def _streams(stem: str = _STEM) -> list[LoadedOutputStream]:
    return [
        LoadedOutputStream(head_name=stem, output_id=f"out-{i}", output_index=i, label=label, values=[v] * 4)
        for i, (label, v) in enumerate([("Happy", 0.6), ("Not happy", 0.4)])
    ]


_EASY = TierCutoffs(loose=0.01, regular=0.02, strict=0.03)


def _easy(stem: str) -> dict[tuple[str, int], TierCutoffs]:
    return {(stem, 0): _EASY, (stem, 1): _EASY}


@pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
@pytest.mark.proves(
    "The score tag is the head output's pooled raw stream rescaled with the calibration Nomarr ships for it"
)
@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.proves("The database keeps each score under a versioned key of label, build, backbone and model.")
@pytest.mark.unit
def test_every_output_becomes_a_score_tag_under_its_versioned_key_with_the_rescaled_value() -> None:
    moods = decide_song_moods(_streams(), [_head()], _easy(_STEM))
    scores = {score.name: float(score.value) for score in moods.head_scores}
    assert set(scores) == {_HAPPY, _NOT_HAPPY}
    for name, index, raw in ((_HAPPY, 0, 0.6), (_NOT_HAPPY, 1, 0.4)):
        p5, p95 = SHIPPED_CALIBRATION[_STEM, index]
        assert scores[name] == pytest.approx((raw - p5) / (p95 - p5), abs=1e-6)
        assert scores[name] != pytest.approx(raw, abs=1e-3)
    assert moods.assignments is not None and moods.assignments.strict


@pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
@pytest.mark.proves("a head Nomarr ships none for gets no score tag")
@pytest.mark.unit
def test_a_head_without_a_shipped_calibration_gets_neither_a_score_nor_a_mood() -> None:
    """The same scores and thresholds give moods for the shipped head above."""
    own = "mood_happy-my-own-1"
    moods = decide_song_moods(_streams(own), [_head(own)], _easy(own))
    assert moods.head_scores == ()
    assert moods.assignments is None
