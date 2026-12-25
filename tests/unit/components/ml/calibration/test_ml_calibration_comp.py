"""Tests for nomarr.components.ml.calibration.ml_calibration_comp module."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.calibration import ml_calibration_comp as module
from nomarr.components.ml.calibration.ml_calibration_comp import (
    SHIPPED_CALIBRATION,
    SHIPPED_TIER_CUTOFFS,
    apply_minmax_calibration,
    apply_minmax_calibration_array,
    calibration_version,
)
from nomarr.components.ml.onnx.ml_known_models_comp import KNOWN_MODELS
from nomarr.helpers.constants.calibration import (
    CALIBRATION_SONGS,
    SHIPPED_CUTOFFS,
    SHIPPED_PERCENTILES,
    SHIPPED_SPREAD,
    Percentiles,
)
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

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
        "The calibration version is a hash of the percentiles and the cut-offs Nomarr ships, of the labels of the heads' outputs and of the format of what applying them writes."
    )
    def test_the_version_changes_with_the_percentiles_the_cut_offs_the_format_and_the_labels(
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
        monkeypatch.undo()
        first_cutoffs = SHIPPED_TIER_CUTOFFS[first]
        changed = TierCutoffs(first_cutoffs.loose, first_cutoffs.regular, 0.99)
        monkeypatch.setattr(module, "SHIPPED_TIER_CUTOFFS", {**SHIPPED_TIER_CUTOFFS, first: changed})
        assert calibration_version(_LABELS) != before


def _calibrated_median(head: str, index: int, low: float, high: float) -> float:
    """The median calibrated score of the songs scoring in [low, high), from the spread of that output.

    The spread has bins of 0.02 on the raw scale, so a score is placed evenly inside its bin.
    """
    p5, p95 = SHIPPED_PERCENTILES[head][index]
    counts = [int(count) for count in SHIPPED_SPREAD[head][index].split()]
    parts = []
    for step, count in enumerate(counts):
        first, last = (step * 0.02 - p5) / (p95 - p5), ((step + 1) * 0.02 - p5) / (p95 - p5)
        start, stop = max(first, low), min(last, high)
        if count and stop > start:
            parts.append((start, stop, count * (stop - start) / (last - first)))
    half, seen = sum(mass for _, _, mass in parts) / 2, 0.0
    for start, stop, mass in parts:
        if seen + mass >= half:
            return start + (stop - start) * (half - seen) / mass
        seen += mass
    raise AssertionError("no song in the range")


@pytest.mark.unit
class TestShippedCutoffs:
    @pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
    @pytest.mark.proves("strict is the score most of them have, which is 1.0, the top of the scale, for every label")
    def test_every_output_has_cut_offs_and_strict_is_the_top_of_the_scale(self) -> None:
        assert set(SHIPPED_CUTOFFS) == set(SHIPPED_PERCENTILES)
        for head, outputs in SHIPPED_CUTOFFS.items():
            assert len(outputs) == len(SHIPPED_PERCENTILES[head])
            assert all(cutoffs.strict == 1.0 for cutoffs in outputs), head

    @pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
    @pytest.mark.proves(
        "The shipped cut-offs come from the scores of 0.5 and more in the library the calibration was measured on"
    )
    def test_the_cut_offs_rise_from_above_one_half(self) -> None:
        for head, outputs in SHIPPED_CUTOFFS.items():
            for cutoffs in outputs:
                assert 0.5 < cutoffs.loose < cutoffs.regular < cutoffs.strict, head

    @pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
    @pytest.mark.proves("regular is the median of those below strict; loose is the median of those below regular")
    def test_the_cut_offs_are_the_medians_the_spread_of_the_calibration_shows(self) -> None:
        """The spread is in bins of 0.02 on the raw scale, which limits how exactly a median can be read from it."""
        for head, outputs in SHIPPED_CUTOFFS.items():
            for index, cutoffs in enumerate(outputs):
                regular = _calibrated_median(head, index, 0.5, cutoffs.strict)
                loose = _calibrated_median(head, index, 0.5, cutoffs.regular)
                assert cutoffs.regular == pytest.approx(regular, abs=0.06), (head, index)
                assert cutoffs.loose == pytest.approx(loose, abs=0.06), (head, index)
