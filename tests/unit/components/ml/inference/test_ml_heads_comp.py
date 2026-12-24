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


@pytest.mark.unit
class TestHeadDecisionToHeadOutputs:
    """Tests for HeadDecision.to_head_outputs() accepting HeadInfo."""

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.proves("The database keeps each score under a versioned key of label, build, backbone and model.")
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
