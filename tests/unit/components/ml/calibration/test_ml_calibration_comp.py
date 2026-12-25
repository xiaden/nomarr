"""Tests for nomarr.components.ml.calibration.ml_calibration_comp module."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.calibration import ml_calibration_comp as module
from nomarr.components.ml.calibration.ml_calibration_comp import (
    SHIPPED_CALIBRATION,
    apply_minmax_calibration,
    apply_minmax_calibration_array,
    calibration_version,
)
from nomarr.components.ml.onnx.ml_known_models_comp import KNOWN_MODELS
from nomarr.helpers.constants.calibration import CALIBRATION_SONGS, SHIPPED_PERCENTILES, SHIPPED_SPREAD, Percentiles

_PAIR = Percentiles(0.2, 0.8)


@pytest.mark.unit
@pytest.mark.mocked
class TestApplyMinmaxCalibration:
    """Tests for ``apply_minmax_calibration``."""

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("p5 becomes 0, p95 becomes 1, and scores beyond them clamp")
    def test_returns_zero_when_score_equals_p5(self) -> None:
        result = apply_minmax_calibration(0.2, _PAIR)

        assert result == pytest.approx(0.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("p5 becomes 0, p95 becomes 1, and scores beyond them clamp")
    def test_returns_one_when_score_equals_p95(self) -> None:
        result = apply_minmax_calibration(0.8, _PAIR)

        assert result == pytest.approx(1.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("scores beyond them clamp")
    def test_clamps_to_zero_when_score_below_p5(self) -> None:
        result = apply_minmax_calibration(0.1, _PAIR)

        assert result == pytest.approx(0.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("scores beyond them clamp")
    def test_clamps_to_one_when_score_above_p95(self) -> None:
        result = apply_minmax_calibration(0.9, _PAIR)

        assert result == pytest.approx(1.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("Scores are rescaled between a 5th and a 95th percentile that Nomarr ships")
    def test_interpolates_score_between_percentiles(self) -> None:
        result = apply_minmax_calibration(0.5, _PAIR)

        assert result == pytest.approx(0.5)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("p5 becomes 0, p95 becomes 1, and scores beyond them clamp")
    def test_a_whole_stream_is_rescaled_like_one_score(self) -> None:
        raw = np.array([0.0, 0.2, 0.35, 0.5, 0.8, 1.0])
        assert apply_minmax_calibration_array(raw, _PAIR).tolist() == pytest.approx(
            [apply_minmax_calibration(float(value), _PAIR) for value in raw]
        )


@pytest.mark.unit
class TestShippedCalibration:
    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves(
        "Each label of each head has its own pair, measured once over the pooled scores of 46,668 songs"
    )
    def test_every_output_of_every_shipped_head_has_a_pair_that_its_spread_confirms(self) -> None:
        """The stored spread is in steps of 0.02, so each percentile must lie in the step its count reaches."""
        assert set(SHIPPED_PERCENTILES) == set(SHIPPED_SPREAD) == set(KNOWN_MODELS)
        for head, outputs in KNOWN_MODELS.items():
            assert len(SHIPPED_PERCENTILES[head]) == len(SHIPPED_SPREAD[head]) == len(outputs)
            for pair, text in zip(SHIPPED_PERCENTILES[head], SHIPPED_SPREAD[head], strict=True):
                counts = [int(count) for count in text.split()]
                assert (len(counts), sum(counts)) == (50, CALIBRATION_SONGS)
                reached = np.cumsum(counts) / CALIBRATION_SONGS
                for share, value in ((0.05, pair.p5), (0.95, pair.p95)):
                    step = int(np.searchsorted(reached, share))
                    assert step / 50 - 0.0002 <= value <= (step + 1) / 50 + 0.0002, (head, share)


_LABELS = dict.fromkeys(SHIPPED_CALIBRATION, "x")


@pytest.mark.unit
class TestCalibrationVersion:
    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.proves(
        "The calibration version is a hash of the percentiles Nomarr ships, of the labels of the heads' outputs and of the format of what applying them writes."
    )
    def test_the_version_changes_with_the_percentiles_the_format_and_the_labels(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        before = calibration_version(_LABELS)
        assert calibration_version(dict(reversed(_LABELS.items()))) == before  # the order says nothing
        first = next(iter(SHIPPED_CALIBRATION))
        assert calibration_version({**_LABELS, first: "renamed"}) != before

        monkeypatch.setattr(module, "MOOD_TAGS_FORMAT", module.MOOD_TAGS_FORMAT + 1)
        assert calibration_version(_LABELS) != before
        monkeypatch.undo()
        monkeypatch.setattr(module, "SHIPPED_CALIBRATION", {**SHIPPED_CALIBRATION, first: Percentiles(0.11, 0.9)})
        assert calibration_version(_LABELS) != before
