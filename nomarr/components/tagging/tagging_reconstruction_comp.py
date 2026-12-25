"""Reconstruct HeadOutput objects from canonical raw output streams."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.calibration.ml_calibration_comp import (
    SHIPPED_CALIBRATION,
    CalibrationKey,
    apply_minmax_calibration,
    mood_tags_to_assignments,
)
from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
from nomarr.components.ml.inference.ml_heads_comp import (
    HeadSpec,
    decide_binary_multiclass,
    decide_multilabel,
    head_is_multiclass,
)
from nomarr.components.tagging.mood_labels_comp import normalize_tag_label
from nomarr.components.tagging.tagging_aggregation_comp import (
    DEFAULT_REGRESSION_THRESHOLDS,
    DEFAULT_STABILITY_THRESHOLDS,
    RegressionThresholds,
    StabilityThresholds,
    aggregate_mood_tags,
    assign_regression_outputs,
)
from nomarr.helpers.constants.calibration import CALIBRATION_RELEASE, Percentiles
from nomarr.helpers.constants.file_tags import MINMAX_CALIBRATION_ID_PREFIX, NOM_PREFIX
from nomarr.helpers.dataclasses.song_tag_dataclass import HeadScore, SongMoods
from nomarr.helpers.dto.ml_dto import HeadOutput, LoadedOutputStream
from nomarr.helpers.tag_key_mapping import is_head_score

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.head_thresholds_dataclass import HeadThresholds
    from nomarr.helpers.dto.ml_head_dto import HeadInfo

logger = logging.getLogger(__name__)

_CALIBRATION_ID = f"{MINMAX_CALIBRATION_ID_PREFIX}{CALIBRATION_RELEASE}"


@dataclass(frozen=True)
class _StreamStats:
    """Recomputed derived stats for one canonical output stream."""

    output_id: str
    output_index: int
    label: str
    pooled_value: float
    std_value: float


def _recompute_stream_stats(values: list[float]) -> tuple[float, float]:
    """Recompute pooled value and std from a raw canonical stream."""
    values_1d = np.asarray([float(value) for value in values], dtype=np.float32)
    if values_1d.size == 0:
        return (0.0, 0.0)
    return (pool_output_stream(values), float(np.std(values_1d, dtype=np.float32)))


def _calibration_scale(percentiles: Percentiles | None) -> float:
    """Return the scale factor that calibration applies to standard deviation."""
    if percentiles is None:
        return 1.0

    span = percentiles.p95 - percentiles.p5
    if span <= 0:
        return 1.0
    return 1.0 / span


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


def _recompute_head_stream_stats(
    head_info: HeadInfo,
    streams: list[LoadedOutputStream],
) -> list[_StreamStats]:
    """Recompute pooled values and stds for every stream in one head."""
    stats: list[_StreamStats] = []
    for stream in streams:
        label = _resolve_stream_label(head_info, stream)
        if label is None:
            continue

        pooled_value, std_value = _recompute_stream_stats(stream.values)
        stats.append(
            _StreamStats(
                output_id=stream.output_id,
                output_index=stream.output_index,
                label=label,
                pooled_value=pooled_value,
                std_value=std_value,
            )
        )

    stats.sort(key=lambda stat: (stat.output_index, stat.output_id))
    return stats


def reconstruct_head_outputs_from_streams(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    calibrations: Mapping[CalibrationKey, Percentiles] | None = None,
    stability_thresholds: StabilityThresholds | None = None,
    regression_thresholds: RegressionThresholds | None = None,
    head_thresholds: Mapping[str, HeadThresholds] | None = None,
) -> list[HeadOutput]:
    """Reconstruct HeadOutputs from canonical raw output streams with optional calibration.

    ``head_thresholds`` holds per-head tier thresholds keyed by head name; heads
    without an entry use the defaults.
    """
    if stability_thresholds is None:
        stability_thresholds = DEFAULT_STABILITY_THRESHOLDS
    if regression_thresholds is None:
        regression_thresholds = DEFAULT_REGRESSION_THRESHOLDS

    grouped_streams = _group_streams_by_head(output_streams)
    all_outputs: list[HeadOutput] = []

    for head_info in head_infos:
        head_name = head_info.name
        if head_name not in grouped_streams:
            logger.debug("[tagging] No output streams for %s, skipping", head_name)
            continue

        stream_stats = _recompute_head_stream_stats(head_info, grouped_streams[head_name])
        if not stream_stats:
            continue

        if head_info.is_regression_head:
            stat = stream_stats[0]
            if len(stream_stats) > 1:
                logger.debug(
                    "[tagging] Regression head %s had %s streams; using first ordered stream only",
                    head_name,
                    len(stream_stats),
                )

            raw_mean = stat.pooled_value
            raw_std = stat.std_value
            calib_data = calibrations.get((head_name, stat.output_index)) if calibrations else None
            calib_scale = _calibration_scale(calib_data)
            applied_calibration_id: str | None = None

            if calib_data is not None:
                mean_val = apply_minmax_calibration(raw_mean, calib_data)
                applied_calibration_id = _CALIBRATION_ID
            else:
                mean_val = raw_mean

            std_val = raw_std * calib_scale
            mean_val = max(0.0, min(1.0, mean_val))

            all_outputs.extend(
                assign_regression_outputs(
                    head_info,
                    head_name,
                    mean_val,
                    std_val,
                    stability_thresholds=stability_thresholds,
                    regression_thresholds=regression_thresholds,
                    log_prefix="reconstruction",
                    applied_calibration_id=applied_calibration_id,
                ),
            )
            continue

        spec = HeadSpec.from_head_info(head_info, (head_thresholds or {}).get(head_name))
        is_multiclass = head_is_multiclass(spec)
        probs = np.zeros(len(spec.labels), dtype=np.float32)
        segment_std_array = np.zeros(len(spec.labels), dtype=np.float32)
        calibration_ids_by_norm_label: dict[str, str | None] = {}

        for stat in stream_stats:
            if not 0 <= stat.output_index < len(spec.labels):
                logger.debug(
                    "[tagging] Output index %s out of range for %s; skipping stream %s",
                    stat.output_index,
                    head_name,
                    stat.output_id,
                )
                continue

            label = str(spec.labels[stat.output_index])
            norm_label = normalize_tag_label(label)
            label_calib = calibrations.get((head_name, stat.output_index)) if calibrations else None
            if label_calib is not None:
                probs[stat.output_index] = apply_minmax_calibration(stat.pooled_value, label_calib)
                calibration_ids_by_norm_label[norm_label] = _CALIBRATION_ID
            else:
                probs[stat.output_index] = stat.pooled_value

            segment_std_array[stat.output_index] = stat.std_value * _calibration_scale(label_calib)

        if is_multiclass:
            result = decide_binary_multiclass(probs, spec, segment_std=segment_std_array)
            selected = result.get("selected", {})
            all_probs_dict = result.get("all_probs", {})
        else:
            result = decide_multilabel(probs, spec, segment_std=segment_std_array)
            selected = result.get("selected", {})
            all_probs_dict = result.get("all_probs", {})

        for label, value_dict in selected.items():
            prob = float(value_dict.get("p", 0.0))
            tier_val = value_dict.get("tier")
            model_key = _build_model_key(head_info, label)
            all_outputs.append(
                HeadOutput(
                    head=head_info,
                    model_key=model_key,
                    label=label,
                    value=prob,
                    tier=tier_val,
                    calibration_id=calibration_ids_by_norm_label.get(normalize_tag_label(label)),
                ),
            )

        for label, prob in all_probs_dict.items():
            if label in selected:
                continue
            model_key = _build_model_key(head_info, label)
            all_outputs.append(
                HeadOutput(
                    head=head_info,
                    model_key=model_key,
                    label=label,
                    value=float(prob),
                    tier=None,
                    calibration_id=calibration_ids_by_norm_label.get(normalize_tag_label(label)),
                ),
            )

    logger.debug("[tagging] Reconstructed %s HeadOutput objects from streams", len(all_outputs))
    return all_outputs


def calibrated_head_outputs(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    head_thresholds: Mapping[str, HeadThresholds],
) -> list[HeadOutput]:
    """The head outputs of a song on the shipped scale, with their tiers.

    Outputs Nomarr ships no calibration for are left out: a raw score means something else for every head.
    """
    outputs = reconstruct_head_outputs_from_streams(
        output_streams, head_infos, calibrations=SHIPPED_CALIBRATION, head_thresholds=head_thresholds
    )
    return [output for output in outputs if output.calibration_id == _CALIBRATION_ID]


def decide_song_moods(
    output_streams: list[LoadedOutputStream],
    head_infos: list[HeadInfo],
    head_thresholds: Mapping[str, HeadThresholds],
) -> SongMoods:
    """A song's mood tiers and head scores from its raw output streams: the one way moods are decided."""
    outputs = calibrated_head_outputs(output_streams, head_infos, head_thresholds)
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
