"""Reconstruct HeadOutput objects from canonical raw output streams."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import TYPE_CHECKING

from nomarr.components.ml.calibration.ml_calibration_comp import (
    SHIPPED_CALIBRATION,
    CalibrationKey,
    apply_minmax_calibration,
    mood_tags_to_assignments,
)
from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
from nomarr.components.ml.inference.ml_heads_comp import reached_tier
from nomarr.components.tagging.mood_labels_comp import normalize_tag_label
from nomarr.components.tagging.tagging_aggregation_comp import aggregate_mood_tags
from nomarr.helpers.constants.calibration import CALIBRATION_RELEASE, Percentiles
from nomarr.helpers.constants.file_tags import MINMAX_CALIBRATION_ID_PREFIX, NOM_PREFIX
from nomarr.helpers.dataclasses.song_tag_dataclass import HeadScore, SongMoods
from nomarr.helpers.dto.ml_dto import HeadOutput, LoadedOutputStream
from nomarr.helpers.tag_key_mapping import is_head_score

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs
    from nomarr.helpers.dto.ml_head_dto import HeadInfo

logger = logging.getLogger(__name__)

_CALIBRATION_ID = f"{MINMAX_CALIBRATION_ID_PREFIX}{CALIBRATION_RELEASE}"


def _build_model_key(head_info: HeadInfo, label: str) -> str:
    """Build a versioned model key from HeadInfo metadata."""
    norm_label = normalize_tag_label(label)
    model_key, _ = head_info.build_versioned_tag_key(
        norm_label,
        calib_method="none",
        calib_version=0,
    )
    return str(model_key)


def _group_streams_by_head(output_streams: list[LoadedOutputStream]) -> dict[str, list[LoadedOutputStream]]:
    """Group enriched loaded output streams by head and deterministic output order."""
    grouped: dict[str, list[LoadedOutputStream]] = defaultdict(list)
    for stream in output_streams:
        grouped[stream.head_name].append(stream)

    for head_streams in grouped.values():
        head_streams.sort(key=lambda stream: (stream.output_index, stream.output_id))
    return grouped


def _resolve_stream_label(head_info: HeadInfo, stream: LoadedOutputStream) -> str | None:
    """Resolve the authoritative label for one stream from discovered head metadata."""
    if 0 <= stream.output_index < len(head_info.labels):
        resolved_label = str(head_info.labels[stream.output_index])
        if stream.label != resolved_label:
            logger.debug(
                "[tagging] Stream label mismatch for %s[%s]: joined=%s head_info=%s; using head metadata",
                head_info.name,
                stream.output_index,
                stream.label,
                resolved_label,
            )
        return resolved_label

    if stream.label:
        return stream.label

    logger.debug(
        "[tagging] Stream %s for %s has output_index=%s outside discovered labels; skipping",
        stream.output_id,
        head_info.name,
        stream.output_index,
    )
    return None


def reconstruct_head_outputs_from_streams(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    calibrations: Mapping[CalibrationKey, Percentiles] | None = None,
    cutoffs: Mapping[CalibrationKey, TierCutoffs] | None = None,
) -> list[HeadOutput]:
    """Reconstruct HeadOutputs from canonical raw output streams with optional calibration.

    An output's value is its pooled score, rescaled when ``calibrations`` has its ``(head name, output index)``.
    It gets a tier only when it was rescaled and ``cutoffs`` has the same key: the tier is the highest cut-off
    of that label the value reaches. Regression heads give no output; no regression head has a shipped calibration.
    """
    grouped_streams = _group_streams_by_head(output_streams)
    all_outputs: list[HeadOutput] = []

    for head_info in head_infos:
        head_name = head_info.name
        if head_name not in grouped_streams:
            logger.debug("[tagging] No output streams for %s, skipping", head_name)
            continue
        if head_info.is_regression_head:
            continue

        for stream in grouped_streams[head_name]:
            label = _resolve_stream_label(head_info, stream)
            if label is None or not 0 <= stream.output_index < len(head_info.labels):
                continue
            key = (head_name, stream.output_index)
            value = pool_output_stream(stream.values)
            label_calib = calibrations.get(key) if calibrations else None
            label_cutoffs = cutoffs.get(key) if cutoffs else None
            tier: str | None = None
            if label_calib is not None:
                value = apply_minmax_calibration(value, label_calib)
                if label_cutoffs is not None:
                    tier = reached_tier(value, label_cutoffs)
            all_outputs.append(
                HeadOutput(
                    head=head_info,
                    model_key=_build_model_key(head_info, label),
                    label=label,
                    value=value,
                    tier=tier,
                    calibration_id=_CALIBRATION_ID if label_calib is not None else None,
                ),
            )

    logger.debug("[tagging] Reconstructed %s HeadOutput objects from streams", len(all_outputs))
    return all_outputs


def calibrated_head_outputs(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    cutoffs: Mapping[CalibrationKey, TierCutoffs],
) -> list[HeadOutput]:
    """The head outputs of a song on the shipped scale, with their tiers.

    Outputs Nomarr ships no calibration for are left out: a raw score means something else for every head.
    """
    outputs = reconstruct_head_outputs_from_streams(
        output_streams, head_infos, calibrations=SHIPPED_CALIBRATION, cutoffs=cutoffs
    )
    return [output for output in outputs if output.calibration_id == _CALIBRATION_ID]


def decide_song_moods(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    cutoffs: Mapping[CalibrationKey, TierCutoffs],
) -> SongMoods:
    """A song's mood tiers and head scores from its raw output streams: the one way moods are decided."""
    outputs = calibrated_head_outputs(output_streams, head_infos, cutoffs)
    return SongMoods(mood_tags_to_assignments(aggregate_mood_tags(outputs)), head_scores_from_outputs(outputs))


def head_scores_from_outputs(head_outputs: list[HeadOutput]) -> tuple[HeadScore, ...]:
    """The score tags of the head outputs that were rescaled with a calibration.

    An output without a shipped calibration carries its raw score, which is never stored as
    a tag. The value is the float's own text (full precision). An output whose key is not a versioned head
    key cannot be recognised as Nomarr's later, so it is logged and left out.
    """
    scores: dict[str, HeadScore] = {}
    for output in head_outputs:
        if output.calibration_id is None or not output.calibration_id.startswith(MINMAX_CALIBRATION_ID_PREFIX):
            continue
        name = f"{NOM_PREFIX}{output.model_key}"
        if not is_head_score(name):
            logger.warning("[tagging] %s is not a versioned head key; its score is not stored", name)
            continue
        scores[name] = HeadScore(name=name, value=str(float(output.value)))
    return tuple(scores.values())
