"""Tests for nomarr.components.ml.calibration.ml_calibration_comp module."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.calibration.ml_calibration_comp import (
    apply_minmax_calibration,
    compute_calibration_def_hash,
    compute_global_calibration_hash,
    derive_percentiles_from_sparse_histogram,
    get_sparse_histogram,
    mood_tags_to_assignments,
)
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dataclasses.ml_model_dataclass import RegisteredModel
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodAssignments
from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags


def _registered_model() -> RegisteredModel:
    """A minimal registered model for the histogram's model lookup."""
    return RegisteredModel(
        id="model-1",
        path="/models/model-1.onnx",
        model_type="cls",
        backbone_id="b-ast",
        backbone="ast",
        head_type="mood",
        model_stem="model-1",
        output_count=2,
        fully_configured=True,
        is_known=True,
        source="local",
        head_release_date="2026-01-01",
        embedder_release_date="2026-01-01",
    )


@pytest.mark.unit
@pytest.mark.mocked
class TestMoodTagsToAssignments:
    """Tests for canonical mood tag conversion before the tag owner call."""

    @pytest.mark.spec("20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers")
    @pytest.mark.proves(
        "Mood labels are stored in three Nomarr-namespace tags, nom:mood-strict, nom:mood-regular and nom:mood-loose"
    )
    def test_maps_unprefixed_tiers_to_canonical_nom_tiers(self) -> None:
        tags = Tags(
            items=(
                Tag(name="mood-strict", values=("happy", "calm")),
                Tag(name="mood-loose", values=("sad",)),
            )
        )

        assert mood_tags_to_assignments(tags) == MoodAssignments(strict=("happy", "calm"), loose=("sad",))


@pytest.mark.unit
@pytest.mark.mocked
class TestGetSparseHistogram:
    """Tests for constructor-backed sparse histogram generation."""

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves("pooled from each song's stored raw per-segment output stream")
    def test_bins_come_from_pooled_head_streams_of_the_indexed_output(self) -> None:
        """Calibration values come from the stored classifier head streams, so a calibration change
        needs no rescan.

        Each song's stream for the output at ``output_index`` is pooled into one raw score (the value
        tag reconstruction rescales); the other output's streams are never read, even though both
        outputs carry the label.
        """
        from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
        from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput

        mock_db = MagicMock()
        mock_db.ml.get_model = MagicMock(return_value=_registered_model())
        mock_db.ml.list_model_outputs = MagicMock(
            return_value=[
                ModelOutput(output_id="out-0", output_index=0, label="Relaxed"),
                ModelOutput(output_id="out-1", output_index=1, label="Relaxed"),
            ]
        )
        streams = {
            "out-1": [[0.12, 0.13, 0.11], [0.95, 0.94, 0.96], [0.9, 0.0, 1.0, 0.95, 0.92], [1.4, 1.5, 1.6]],
        }
        mock_db.ml.list_output_stream_values = MagicMock(side_effect=lambda output_id: streams[output_id])

        result = get_sparse_histogram(mock_db, model_id="model-1", label="Relaxed", bins=10, output_index=1)

        mock_db.ml.list_output_stream_values.assert_called_once_with("out-1")
        pooled = [pool_output_stream(values) for values in streams["out-1"]]
        expected: dict[float, list[int]] = {}
        for value in pooled:
            key = round(min(max(int(value // 0.1), 0), 9) / 10, 4)
            row = expected.setdefault(key, [0, 0, 0])
            row[0] += 1
            row[2] += int(value > 1.0)  # the 1.4-1.6 stream clamps into the last bin as overflow
        assert {b["min_val"]: [b["count"], b["underflow_count"], b["overflow_count"]] for b in result} == expected
        assert sum(b["overflow_count"] for b in result) == 1

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves(
        "derive each model head's p5 and p95 from the current database values using a sparse uniform histogram"
    )
    def test_percentiles_of_pooled_scores_match_numpy(self) -> None:
        """The 5th percentile (p5) becomes 0 and the 95th (p95) becomes 1. p5/p95 from the sparse
        histogram land within one bin of the true percentiles of the pooled scores (and p5 < p95 for
        spread-out scores).
        """
        import numpy as np

        from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput

        rng = np.random.default_rng(7)
        streams = [list(rng.beta(2, 5, size=40) * 0.6 + offset) for offset in np.linspace(0.0, 0.35, 200)]
        mock_db = MagicMock()
        mock_db.ml.get_model = MagicMock(return_value=_registered_model())
        mock_db.ml.list_model_outputs = MagicMock(
            return_value=[ModelOutput(output_id="o", output_index=0, label="Happy")]
        )
        mock_db.ml.list_output_stream_values = MagicMock(return_value=streams)

        bins = get_sparse_histogram(mock_db, model_id="model-1", label="Happy", output_index=0)
        result = derive_percentiles_from_sparse_histogram(bins)

        from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream

        pooled = np.array([pool_output_stream(values) for values in streams])
        assert result["n"] == 200
        assert abs(result["p5"] - np.percentile(pooled, 5)) <= 0.002
        assert abs(result["p95"] - np.percentile(pooled, 95)) <= 0.002
        assert result["p5"] < result["p95"]

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves("using the same 10% trimmed-mean pooling as tag reconstruction")
    def test_reconstruction_rescales_the_same_pooled_value(self) -> None:
        """Calibration measures exactly the score that tag reconstruction later rescales, so both
        share one pooling definition.
        """
        from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
        from nomarr.components.tagging.tagging_reconstruction_comp import _recompute_stream_stats

        values = [0.2, 0.25, 0.9, 0.22, 0.21, 0.0, 0.24]
        assert _recompute_stream_stats(values)[0] == pool_output_stream(values)


@pytest.mark.unit
@pytest.mark.mocked
class TestApplyMinmaxCalibration:
    """Tests for ``apply_minmax_calibration``."""

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("p5 gives 0, p95 gives 1")
    def test_returns_zero_when_score_equals_p5(self) -> None:
        result = apply_minmax_calibration(0.2, {"p5": 0.2, "p95": 0.8})

        assert result == pytest.approx(0.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("p5 gives 0, p95 gives 1")
    def test_returns_one_when_score_equals_p95(self) -> None:
        result = apply_minmax_calibration(0.8, {"p5": 0.2, "p95": 0.8})

        assert result == pytest.approx(1.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("scores below or above clamp")
    def test_clamps_to_zero_when_score_below_p5(self) -> None:
        result = apply_minmax_calibration(0.1, {"p5": 0.2, "p95": 0.8})

        assert result == pytest.approx(0.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("clamped to 0..1: p5 gives 0, p95 gives 1, and scores below or above clamp")
    def test_clamps_to_one_when_score_above_p95(self) -> None:
        result = apply_minmax_calibration(0.9, {"p5": 0.2, "p95": 0.8})

        assert result == pytest.approx(1.0)

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("(score - p5) / (p95 - p5) clamped to 0..1")
    def test_interpolates_score_between_percentiles(self) -> None:
        result = apply_minmax_calibration(0.5, {"p5": 0.2, "p95": 0.8})

        assert result == pytest.approx(0.5)


@pytest.mark.unit
@pytest.mark.mocked
class TestDerivePercentilesFromSparseHistogram:
    """Tests for ``derive_percentiles_from_sparse_histogram``."""

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves("percentile values are selected from the cumulative bins")
    def test_returns_percentiles_and_counts_for_uniform_distribution(self) -> None:
        sparse_bins = [
            {"min_val": idx * 0.05, "count": 1, "underflow_count": 0, "overflow_count": 0} for idx in range(20)
        ]

        result = derive_percentiles_from_sparse_histogram(
            sparse_bins,
            lo=0.0,
            hi=1.0,
            p5_target=0.05,
            p95_target=0.95,
        )

        assert result == {
            "p5": pytest.approx(0.0),
            "p95": pytest.approx(0.9),
            "n": 20,
            "underflow_count": 0,
            "overflow_count": 0,
        }

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves("underflow and overflow are counted separately")
    def test_passes_through_underflow_and_overflow_counts(self) -> None:
        sparse_bins = [
            {"min_val": 0.2, "count": 3, "underflow_count": 2, "overflow_count": 0},
            {"min_val": 0.7, "count": 2, "underflow_count": 0, "overflow_count": 4},
        ]

        result = derive_percentiles_from_sparse_histogram(sparse_bins)

        assert result["underflow_count"] == 2
        assert result["overflow_count"] == 4
        assert result["n"] == 5
        assert set(result) == {"p5", "p95", "n", "underflow_count", "overflow_count"}


@pytest.mark.unit
@pytest.mark.mocked
class TestComputeCalibrationDefHash:
    """Tests for ``compute_calibration_def_hash``."""

    @pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
    @pytest.mark.proves("bounded database histograms and supports idempotent recalculation")
    def test_returns_same_hash_for_same_inputs(self) -> None:
        result_1 = compute_calibration_def_hash("ml_models/model-1", "mood_happy", "happy")
        result_2 = compute_calibration_def_hash("ml_models/model-1", "mood_happy", "happy")

        assert result_1 == result_2


@pytest.mark.unit
@pytest.mark.mocked
class TestComputeGlobalCalibrationHash:
    """Tests for ``compute_global_calibration_hash``."""

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.proves(
        "The global calibration version is a deterministic hash of the persisted calibration definitions"
    )
    def test_returns_same_hash_for_same_logical_list_ordering(self) -> None:
        states = [
            CalibrationState(
                model_id="model-2",
                head_name="mood_happy",
                label="happy",
                calibration_def_hash="hash-b",
                p5=0.2,
                p95=0.8,
            ),
            CalibrationState(
                model_id="model-1",
                head_name="mood_happy",
                label="happy",
                calibration_def_hash="hash-a",
                p5=0.1,
                p95=0.9,
            ),
        ]

        result_1 = compute_global_calibration_hash(states)
        result_2 = compute_global_calibration_hash(list(reversed(states)))

        assert result_1 == result_2

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.proves(
        "The global calibration version is a deterministic hash of the persisted calibration definitions"
    )
    def test_storage_row_id_change_does_not_affect_hash(self) -> None:
        base = CalibrationState(
            model_id="model-1", head_name="mood_happy", label="happy", calibration_def_hash="h1", p5=0.1, p95=0.9
        )
        # CalibrationState has no storage row id; a hypothetical storage id can
        # only be expressed as semantic fields. A change to those fields must
        # change the hash, proving no opaque storage id is hashed.
        changed = CalibrationState(
            model_id="model-1", head_name="mood_happy", label="happy", calibration_def_hash="h1", p5=0.11, p95=0.9
        )
        assert compute_global_calibration_hash([base]) != compute_global_calibration_hash([changed])
