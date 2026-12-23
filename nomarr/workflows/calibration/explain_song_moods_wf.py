"""Explain a song's mood tags: each head's raw score, its calibrated score, and its tier.

Uses exactly the reconstruction and aggregation the tagger uses
(``write_calibrated_tags_wf``), run once without and once with calibration,
so the explanation cannot drift from what gets written.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from nomarr.components.ml.calibration.ml_calibration_state_comp import load_calibration_lookup, load_head_thresholds
from nomarr.components.ml.inference.ml_output_stream_store_comp import (
    build_output_stream_lookup,
    load_output_streams_for_song,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.components.tagging.tagging_aggregation_comp import aggregate_mood_tiers
from nomarr.components.tagging.tagging_reconstruction_comp import reconstruct_head_outputs_from_streams

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.ml_head_dto import HeadInfo
    from nomarr.persistence.db import Database

# Tier names the aggregator uses, in the vocabulary the UI shows.
_TIER_NAMES = {
    "high": "strict",
    "strict": "strict",
    "medium": "regular",
    "norm": "regular",
    "normal": "regular",
    "low": "loose",
}


def explain_song_moods_workflow(db: Database, models_dir: str, song: SongIdentity) -> dict[str, Any]:
    """Return ``{"available", "calibrated", "heads": [...], "moods": {tier: [moods]}}`` for one song.

    ``available`` is False when the song has no stored model outputs yet.
    Each head row: ``head``, ``backbone``, ``label``, ``raw``, ``calibrated``,
    ``tier`` (strict / regular / loose, or None when below every tier).
    """
    stored = db.library.get_song(song)
    heads = cast("list[HeadInfo]", discover_heads(models_dir, db))
    if stored is None or not heads:
        return {"available": False, "calibrated": False, "heads": [], "moods": {}}
    streams = load_output_streams_for_song(
        db, song, stored.path, heads, output_lookup=build_output_stream_lookup(db, heads), requeue=False
    )
    if not streams:
        return {"available": False, "calibrated": False, "heads": [], "moods": {}}

    calibrations = load_calibration_lookup(db)
    raw = {(o.head.name, o.label): o.value for o in reconstruct_head_outputs_from_streams(streams, heads)}
    calibrated = reconstruct_head_outputs_from_streams(
        streams, heads, calibrations=calibrations, head_thresholds=load_head_thresholds(db)
    )
    rows: list[dict[str, Any]] = [
        {
            "head": output.head.name,
            "backbone": output.head.backbone,
            "label": output.label,
            "raw": raw.get((output.head.name, output.label)),
            "calibrated": output.value,
            "tier": _TIER_NAMES.get(output.tier or ""),
        }
        for output in calibrated
    ]
    rows.sort(key=lambda row: (row["tier"] is None, -float(row["calibrated"] or 0.0)))
    moods = {name.removeprefix("nom:mood-"): values for name, values in aggregate_mood_tiers(calibrated).items()}
    return {"available": True, "calibrated": bool(calibrations), "heads": rows, "moods": moods}
