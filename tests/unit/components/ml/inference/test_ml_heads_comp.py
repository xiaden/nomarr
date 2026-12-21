"""Tests for ``nomarr.components.ml.inference.ml_heads_comp``."""

from __future__ import annotations

import pytest

from nomarr.components.ml.inference.ml_heads_comp import HeadDecision, HeadSpec
from nomarr.helpers.dto.ml_head_dto import HeadInfo


def _make_head_info(head_type: str = "sigmoid") -> HeadInfo:
    return HeadInfo(
        name="mood_happy",
        labels=["happy", "not_happy"],
        backbone="effnet",
        head_type=head_type,
        model_stem="mood_happy",
        model_path="/models/effnet/heads/sigmoid/mood_happy.onnx",
        embedding_graph="",
    )


def _make_multilabel_spec() -> HeadSpec:
    return HeadSpec(name="mood_happy", kind="sigmoid", labels=["happy", "not_happy"])


def _make_regression_spec() -> HeadSpec:
    return HeadSpec(
        name="approachability_regression",
        kind="regression",
        labels=["approachability"],
    )


@pytest.mark.unit
class TestHeadDecisionToHeadOutputs:
    """Tests for HeadDecision.to_head_outputs() accepting HeadInfo."""

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_key_builder_produces_versioned_tag_key(self) -> None:
        spec = _make_multilabel_spec()
        details = {"happy": {"p": 0.9, "tier": "high"}}
        decision = HeadDecision(spec, details, {})
        hi = _make_head_info()

        def key_builder(label):
            return f"versioned_{label}"

        outputs = decision.to_head_outputs(hi, key_builder=key_builder)

        assert any(o.model_key == "versioned_happy" for o in outputs)

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_key_builder_sets_calibration_id_from_build_versioned_tag_key(self) -> None:
        spec = _make_multilabel_spec()
        details = {"happy": {"p": 0.9, "tier": "high"}}
        decision = HeadDecision(spec, details, {})
        hi = _make_head_info()

        outputs = decision.to_head_outputs(
            hi,
            key_builder=lambda label: (f"versioned_{label}", "none_0"),
        )

        happy_out = next(o for o in outputs if o.label == "happy")
        assert happy_out.calibration_id == "none_0"

    @pytest.mark.spec("20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi")
    def test_all_probs_key_builder_sets_calibration_id(self) -> None:
        spec = _make_multilabel_spec()
        details: dict[str, dict[str, float | str]] = {}
        all_probs: dict[str, float] = {"happy": 0.9}
        decision = HeadDecision(spec, details, all_probs)
        hi = _make_head_info()

        outputs = decision.to_head_outputs(
            hi,
            key_builder=lambda label: (f"versioned_{label}", "none_0"),
        )

        happy_out = next(o for o in outputs if o.label == "happy")
        assert happy_out.calibration_id == "none_0"
