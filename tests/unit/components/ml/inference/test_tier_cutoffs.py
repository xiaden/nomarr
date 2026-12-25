"""A label's tier is decided only by that label's own cut-offs on the calibrated scale."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
from nomarr.components.ml.inference.ml_heads_comp import reached_tier
from nomarr.components.tagging.tagging_reconstruction_comp import reconstruct_head_outputs_from_streams
from nomarr.helpers.constants.calibration import Percentiles
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs
from nomarr.helpers.dto.ml_dto import LoadedOutputStream

pytestmark = pytest.mark.unit

_SPEC = "20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab"
_IDENTITY = Percentiles(0.0, 1.0)  # the calibrated score is the raw score
_HEAD = "mood_happy-msd-musicnn-1"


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


def _streams(head: _Head, streams: list[list[float]]) -> list[LoadedOutputStream]:
    return [
        LoadedOutputStream(
            head_name=head.name, output_id=f"{head.name}-{i}", output_index=i, label=label, values=values
        )
        for i, (label, values) in enumerate(zip(head.labels, streams, strict=True))
    ]


def _tiers(
    head: _Head, streams: list[list[float]], cutoffs: dict[tuple[str, int], TierCutoffs]
) -> dict[str, str | None]:
    outputs = reconstruct_head_outputs_from_streams(
        _streams(head, streams),
        [head],  # type: ignore[list-item]
        calibrations={(head.name, i): _IDENTITY for i in range(len(head.labels))},
        cutoffs=cutoffs,
    )
    return {output.label: output.tier for output in outputs}


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("a song's score reaches a tier when it is at or above that cut-off")
@pytest.mark.parametrize(
    ("score", "tier"),
    [(0.49, None), (0.5, "low"), (0.62, "low"), (0.625, "medium"), (0.74, "medium"), (0.75, "high"), (1.0, "high")],
)
def test_a_score_reaches_a_tier_when_it_equals_the_cut_off_and_not_just_below(score: float, tier: str | None) -> None:
    assert reached_tier(score, TierCutoffs(loose=0.5, regular=0.625, strict=0.75)) == tier


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("Each label has its own loose, regular and strict cut-off on the calibrated scale")
def test_each_label_of_a_head_is_decided_by_its_own_cut_offs() -> None:
    head = _Head(_HEAD, ["Happy", "Not happy"])
    cutoffs = {
        (_HEAD, 0): TierCutoffs(loose=0.5, regular=0.625, strict=0.75),
        (_HEAD, 1): TierCutoffs(loose=0.25, regular=0.375, strict=0.5),
    }
    same_score = [[0.5] * 4, [0.5] * 4]
    assert _tiers(head, same_score, cutoffs) == {"Happy": "low", "Not happy": "high"}  # equal counts as reached
    just_below = [[0.4999] * 4, [0.2499] * 4]
    assert _tiers(head, just_below, cutoffs) == {"Happy": None, "Not happy": None}


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("How much a score varies along the song does not change its tier.")
def test_a_score_that_varies_strongly_gets_the_tier_of_a_steady_one_with_the_same_pooled_score() -> None:
    head = _Head(_HEAD, ["Happy", "Not happy"])
    cutoffs = {key: TierCutoffs(loose=0.25, regular=0.375, strict=0.625) for key in ((_HEAD, 0), (_HEAD, 1))}
    steady = [0.75] * 8
    swinging = [0.5, 1.0] * 4
    assert pool_output_stream(steady) == pytest.approx(pool_output_stream(swinging))
    assert np.std(swinging) > 0.2 > np.std(steady)
    assert _tiers(head, [steady, steady], cutoffs) == _tiers(head, [swinging, swinging], cutoffs)
    assert _tiers(head, [swinging, swinging], cutoffs)["Happy"] == "high"


@pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
@pytest.mark.proves("Heads use only a part of their range and each a different one.")
def test_calibration_is_looked_up_per_head_when_labels_repeat() -> None:
    """mood_aggressive and mood_relaxed both emit "Relaxed"; each head's Relaxed is rescaled with
    its own p5/p95, never the other head's.
    """
    heads = [_Head("mood_aggressive", ["Aggressive", "Relaxed"]), _Head("mood_relaxed", ["Relaxed", "Not relaxed"])]
    raw = {"mood_aggressive": (0.4, 0.6), "mood_relaxed": (0.6, 0.4)}
    streams = [stream for head in heads for stream in _streams(head, [[value] * 4 for value in raw[head.name]])]
    outputs = reconstruct_head_outputs_from_streams(
        streams,
        heads,  # type: ignore[arg-type]
        calibrations={("mood_aggressive", 1): Percentiles(0.5, 0.7), ("mood_relaxed", 0): Percentiles(0.0, 1.0)},
    )
    relaxed = {o.head.name: round(o.value, 3) for o in outputs if o.label == "Relaxed" and o.calibration_id}
    assert relaxed == {"mood_aggressive": 0.5, "mood_relaxed": 0.6}
