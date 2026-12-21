"""Tests for ``nomarr.components.ml.onnx.ml_head``."""

from __future__ import annotations

import pytest

from nomarr.components.ml.onnx.ml_head import ONNXHeadModel
from nomarr.helpers.dto.ml_head_dto import HeadInfo


def _make_head_info() -> HeadInfo:
    return HeadInfo(
        name="mood_happy",
        labels=["happy", "not_happy"],
        backbone="effnet",
        head_type="sigmoid",
        model_stem="mood_happy",
        model_path="/models/effnet/heads/sigmoid/mood_happy.onnx",
        embedding_graph="",
    )


def _make_regression_head_info() -> HeadInfo:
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


@pytest.mark.unit
class TestONNXHeadModelWithRealMeta:
    """Tests that ONNXHeadModel composition with real HeadInfo works correctly."""

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_build_versioned_tag_key_through_meta(self) -> None:
        hi = _make_head_info()
        model = ONNXHeadModel("/models/effnet/heads/sigmoid/mood_happy.onnx", meta=hi)
        key, cal_id = model.meta.build_versioned_tag_key("happy")
        assert key == "happy_effnet_mood_happy"
        assert cal_id == "none_0"
