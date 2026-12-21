"""Tests for ``nomarr.components.ml.inference.ml_head_pipeline_comp``."""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_head_pipeline_comp import (
    _build_tag_key,
    run_heads,
    run_single_head,
)
from nomarr.components.ml.onnx.ml_head import ONNXHeadModel
from nomarr.helpers.dto.ml_head_dto import HeadInfo


def _mock_head_model(path: str = "/models/effnet/heads/sigmoid/mood.onnx") -> MagicMock:
    """Build a mock ONNXHeadModel with a meta attribute set up."""
    mock = MagicMock()
    mock._path = path
    return mock


@pytest.mark.unit
class TestBuildTagKey:
    """Tests for _build_tag_key()."""

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_normalizes_non_prefix_to_not(self) -> None:
        """normalize_tag_label converts 'non_*' -> 'not_*' before key building."""
        mock_model = _mock_head_model()
        mock_model.meta.build_versioned_tag_key.return_value = ("not_happy_effnet_mood", "none_0")

        _build_tag_key("non_happy", head_model=mock_model)

        positional, _ = mock_model.meta.build_versioned_tag_key.call_args
        assert positional[0] == "not_happy"


def _make_sigmoid_head_info() -> HeadInfo:
    """Real HeadInfo for a sigmoid (multilabel) head."""
    return HeadInfo(
        name="mood_happy",
        labels=["happy", "not_happy"],
        backbone="effnet",
        head_type="sigmoid",
        model_stem="mood_happy",
        model_path="/models/effnet/heads/sigmoid/mood_happy.onnx",
        embedding_graph="",
        is_regression_head=False,
    )


def _make_regression_head_info() -> HeadInfo:
    """Real HeadInfo for a regression head."""
    return HeadInfo(
        name="approachability_regression",
        labels=["approachability"],
        backbone="effnet",
        head_type="regression",
        model_stem="approachability_regression",
        model_path="/models/effnet/heads/regression/approachability_regression.onnx",
        embedding_graph="",
        is_regression_head=True,
    )


class _StubSigmoidHeadModel(ONNXHeadModel):
    """Typed test double that returns deterministic sigmoid scores."""

    def _run(self, embeddings: np.ndarray) -> np.ndarray:
        return np.array([[0.9, 0.1]], dtype=np.float32)


class _StubSigmoidMultiSegmentHeadModel(ONNXHeadModel):
    """Typed test double that returns deterministic multilabel segment scores."""

    def _run(self, embeddings: np.ndarray) -> np.ndarray:
        return np.array(
            [
                [0.9, 0.1],
                [0.8, 0.2],
                [0.7, 0.3],
            ],
            dtype=np.float32,
        )


class _StubRegressionMultiSegmentHeadModel(ONNXHeadModel):
    """Typed test double that returns deterministic regression segment scores."""

    def _run(self, embeddings: np.ndarray) -> np.ndarray:
        return np.array(
            [
                [0.65],
                [0.75],
                [0.85],
            ],
            dtype=np.float32,
        )


@pytest.mark.unit
class TestRunSingleHeadWithRealObjects:
    """Tests for run_single_head() using real HeadInfo + ONNXHeadModel (no ONNX session)."""

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_tag_keys_use_versioned_format(self) -> None:
        hi = _make_sigmoid_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)

        def predict_fn():
            return np.array([[0.9, 0.1]], dtype=np.float32)

        result = run_single_head(model, predict_fn)

        assert result.head_outputs is not None
        model_keys = [o.model_key for o in result.head_outputs]
        assert "happy_effnet_mood_happy" in model_keys
        assert "not_happy_effnet_mood_happy" in model_keys

    @pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
    def test_head_outputs_created_from_real_head_info(self) -> None:
        hi = _make_sigmoid_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)

        def predict_fn():
            return np.array([[0.9, 0.1]], dtype=np.float32)

        result = run_single_head(model, predict_fn)

        assert result.head_outputs is not None
        assert len(result.head_outputs) > 0
        happy_outputs = [o for o in result.head_outputs if o.label == "happy"]
        assert len(happy_outputs) == 1
        assert happy_outputs[0].head is hi
        assert happy_outputs[0].tier == "high"

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    @pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
    def test_classification_head_captures_raw_output_streams_by_output_index(self) -> None:
        hi = _make_sigmoid_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)

        def predict_fn() -> np.ndarray:
            return np.array(
                [
                    [0.9, 0.1],
                    [0.8, 0.2],
                    [0.7, 0.3],
                ],
                dtype=np.float32,
            )

        result = run_single_head(model, predict_fn)

        assert result.raw_output_streams is not None
        assert [stream.output_index for stream in result.raw_output_streams] == [0, 1]
        assert result.raw_output_streams[0].values == pytest.approx([0.9, 0.8, 0.7])
        assert result.raw_output_streams[1].values == pytest.approx([0.1, 0.2, 0.3])

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    @pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
    def test_regression_head_captures_single_raw_output_stream(self) -> None:
        hi = _make_regression_head_info()
        model = ONNXHeadModel(
            "/models/effnet/heads/regression/approachability_regression.onnx",
            meta=hi,
        )

        def predict_fn() -> np.ndarray:
            return np.array(
                [
                    [0.65],
                    [0.75],
                    [0.85],
                ],
                dtype=np.float32,
            )

        result = run_single_head(model, predict_fn)

        assert result.raw_output_streams is not None
        assert len(result.raw_output_streams) == 1
        assert result.raw_output_streams[0].output_index == 0
        assert result.raw_output_streams[0].values == pytest.approx([0.65, 0.75, 0.85])

    @pytest.mark.spec("20261221-073411-one-failing-backbone-or-head-does-not-stop-the-others")
    def test_predict_fn_exception_yields_error_processing(self) -> None:
        hi = _make_sigmoid_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)

        def failing_predict() -> np.ndarray:
            raise RuntimeError("session not loaded")

        result = run_single_head(model, failing_predict)

        assert result.status == "error_processing"
        assert result.error is not None
        assert "session not loaded" in result.error


@pytest.mark.unit
class TestRunHeads:
    """Tests for run_heads() — dispatches multiple heads in parallel."""

    @pytest.mark.spec("20261221-061019-inference-uses-bounded-long-lived-thread-pools-never-per-song-thread-cre")
    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_run_heads_aggregates_raw_output_streams_by_model_path(self) -> None:
        sigmoid_head_info = _make_sigmoid_head_info()
        regression_head_info = _make_regression_head_info()
        sigmoid_head = _StubSigmoidMultiSegmentHeadModel(sigmoid_head_info.model_path, meta=sigmoid_head_info)
        regression_head = _StubRegressionMultiSegmentHeadModel(
            regression_head_info.model_path,
            meta=regression_head_info,
        )

        result = run_heads(
            [sigmoid_head, regression_head],
            np.zeros((3, 64), dtype=np.float32),
        )

        assert result.heads_succeeded == 2
        assert set(result.raw_output_streams_by_model_path) == {
            sigmoid_head_info.model_path,
            regression_head_info.model_path,
        }
        assert [
            stream.output_index for stream in result.raw_output_streams_by_model_path[sigmoid_head_info.model_path]
        ] == [0, 1]
        assert result.raw_output_streams_by_model_path[sigmoid_head_info.model_path][0].values == pytest.approx(
            [0.9, 0.8, 0.7]
        )
        assert result.raw_output_streams_by_model_path[sigmoid_head_info.model_path][1].values == pytest.approx(
            [0.1, 0.2, 0.3]
        )
        assert [
            stream.output_index for stream in result.raw_output_streams_by_model_path[regression_head_info.model_path]
        ] == [0]
        assert result.raw_output_streams_by_model_path[regression_head_info.model_path][0].values == pytest.approx(
            [0.65, 0.75, 0.85]
        )
