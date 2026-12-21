"""Per-classifier tier thresholds.

Each classifier has its own thresholds instead of one global number, tunable in Research; the defaults are the
original restrictive values.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_heads_comp import HeadSpec, decide_binary_multiclass
from nomarr.components.tagging.tagging_reconstruction_comp import reconstruct_head_outputs_from_streams
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS, HeadThresholds
from nomarr.helpers.dto.ml_dto import LoadedOutputStream

pytestmark = pytest.mark.unit


def _tier(spec: HeadSpec, happy: float, std: float = 0.0) -> str | None:
    result = decide_binary_multiclass(
        np.array([happy, 1 - happy], dtype=np.float32), spec, segment_std=np.array([std, std], dtype=np.float32)
    )
    return result["selected"].get("Happy", {}).get("tier")


@pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
def test_defaults_are_the_original_restrictive_values() -> None:
    assert DEFAULT_HEAD_THRESHOLDS.to_dict() == {
        "loose": 0.6,
        "regular": 0.75,
        "strict": 0.8,
        "max_std_strict": 0.08,
        "max_std_regular": 0.15,
        "max_std_any": 0.25,
    }
    default_spec = HeadSpec.build("mood_happy", "multiclass", ["Happy", "Not happy"])
    assert [_tier(default_spec, p) for p in (0.55, 0.65, 0.77, 0.85)] == [None, "low", "medium", "high"]


@pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
def test_a_heads_own_cut_offs_decide_its_tier() -> None:
    own = HeadThresholds(loose=0.5, regular=0.55, strict=0.6)
    spec = HeadSpec.build("mood_happy", "multiclass", ["Happy", "Not happy"], own)
    assert [_tier(spec, p) for p in (0.45, 0.52, 0.57, 0.65)] == [None, "low", "medium", "high"]


@pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
def test_a_heads_own_stability_caps_are_used() -> None:
    lenient = HeadThresholds(max_std_strict=0.3, max_std_regular=0.4, max_std_any=0.5)
    default_spec = HeadSpec.build("mood_happy", "multiclass", ["Happy", "Not happy"])
    lenient_spec = HeadSpec.build("mood_happy", "multiclass", ["Happy", "Not happy"], lenient)
    assert _tier(default_spec, 0.9, std=0.2) == "low"  # default caps: std 0.2 >= 0.15 -> at most loose
    assert _tier(lenient_spec, 0.9, std=0.2) == "high"


@dataclass
class _Head:
    name: str
    labels: list[str]
    head_type: str = "multiclass"
    is_regression_head: bool = False

    def build_versioned_tag_key(
        self, label: str, calib_method: str = "none", calib_version: int = 0
    ) -> tuple[str, str]:
        return (f"{self.name}:{label}", "none_0")


@pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
def test_reconstruction_applies_thresholds_by_head_name_only() -> None:
    heads = [_Head("mood_happy", ["Happy", "Not happy"]), _Head("mood_party", ["Party", "Not party"])]
    streams = [
        LoadedOutputStream(
            head_name=head.name, output_id=f"{head.name}-{i}", output_index=i, label=label, values=[v] * 4
        )
        for head in heads
        for i, (label, v) in enumerate(zip(head.labels, (0.7, 0.3), strict=True))
    ]
    outputs = reconstruct_head_outputs_from_streams(
        streams,
        heads,  # type: ignore[arg-type]
        head_thresholds={"mood_happy": HeadThresholds(loose=0.5, regular=0.6, strict=0.65)},
    )
    tiers = {(output.head.name, output.label): output.tier for output in outputs if output.tier}
    assert tiers == {("mood_happy", "Happy"): "high", ("mood_party", "Party"): "low"}


@pytest.mark.spec("20261221-073411-a-head-threshold-set-with-out-of-range-unordered-or-unknown-fields-is-re")
@pytest.mark.parametrize(
    "values",
    [
        {"loose": 0.8, "regular": 0.7, "strict": 0.9},
        {"max_std_strict": 0.3, "max_std_regular": 0.2},
        {"strict": 1.2},
        {"loose": 0},
        {"gap": 0.1},
    ],
)
def test_invalid_thresholds_are_rejected(values: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        HeadThresholds.from_dict(values)


@pytest.mark.spec("20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor")
def test_calibration_is_looked_up_per_head_when_labels_repeat() -> None:
    """mood_aggressive and mood_relaxed both emit "Relaxed"; each head's Relaxed is rescaled with its own
    p5/p95, never the other head's.
    """
    heads = [_Head("mood_aggressive", ["Aggressive", "Relaxed"]), _Head("mood_relaxed", ["Relaxed", "Not relaxed"])]
    raw = {"mood_aggressive": (0.4, 0.6), "mood_relaxed": (0.6, 0.4)}
    streams = [
        LoadedOutputStream(
            head_name=head.name, output_id=f"{head.name}-{i}", output_index=i, label=label, values=[v] * 4
        )
        for head in heads
        for i, (label, v) in enumerate(zip(head.labels, raw[head.name], strict=True))
    ]
    calibrations = {
        ("mood_aggressive", "Relaxed"): {"p5": 0.5, "p95": 0.7, "calibration_def_hash": "a"},
        ("mood_relaxed", "Relaxed"): {"p5": 0.0, "p95": 1.0, "calibration_def_hash": "r"},
    }
    outputs = reconstruct_head_outputs_from_streams(
        streams,
        heads,  # type: ignore[arg-type]
        calibrations=calibrations,
        head_thresholds={name: HeadThresholds(loose=0.01, regular=0.02, strict=0.03) for name in raw},
    )
    relaxed = {o.head.name: round(o.value, 3) for o in outputs if o.label == "Relaxed"}
    assert relaxed == {"mood_aggressive": 0.5, "mood_relaxed": 0.6}
