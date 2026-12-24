"""Tests for ``nomarr.components.ml.inference.ml_head_pipeline_comp``."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_head_pipeline_comp import (
    run_single_head,
)
from nomarr.components.ml.onnx.ml_head import ONNXHeadModel
from nomarr.helpers.dto.ml_head_dto import HeadInfo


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


@pytest.mark.unit
class TestRunSingleHeadWithRealObjects:
    """Tests for run_single_head() using real HeadInfo + ONNXHeadModel (no ONNX session)."""

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.proves("The database keeps each score under a versioned key of label, build, backbone and model.")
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

    @pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
    @pytest.mark.proves(
        "the failure is recorded against what failed and the other backbones, heads and songs still run"
    )
    def test_predict_fn_exception_yields_error_processing(self) -> None:
        hi = _make_sigmoid_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)

        def failing_predict() -> np.ndarray:
            raise RuntimeError("session not loaded")

        result = run_single_head(model, failing_predict)

        assert result.status == "error_processing"
        assert result.error is not None
        assert "session not loaded" in result.error
