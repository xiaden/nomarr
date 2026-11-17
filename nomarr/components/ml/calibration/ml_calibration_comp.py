"""Calibration module - generates and applies calibrations from library data.

Min-max calibration normalizes raw model outputs to a common scale [0, 1] based on
the empirical distribution of predictions across the user's library. This ensures
all models use comparable score ranges without forcing specific tag prevalence.
"""

from __future__ import annotations

import json
import logging
import os
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from nomarr.components.ml.inference.ml_embed_comp import pool_output_stream
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodAssignments
from nomarr.helpers.dto.ml_dto import SaveCalibrationSidecarsResult

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.ml_model_dataclass import RegisteredModel
    from nomarr.helpers.dataclasses.tags_dataclass import Tags
    from nomarr.persistence.db import Database


def mood_tags_to_assignments(mood_tags: Tags | None, shares: Mapping[str, int] | None = None) -> MoodAssignments | None:
    """Canonicalize aggregated mood tags into the tag owner's assignment value.

    The tag owner validates and canonicalizes again before SQL; this conversion
    only maps the aggregation output's unprefixed tier names (``mood-strict``)
    onto the owner's literal ``nom:`` tiers and normalizes values to strings.

    ``shares`` (slug -> whole percent, see ``helpers/constants/head_shares``) are
    published with the tiers. ``None`` means no mood output and no shares: the
    owner's clear-all representation; the marker is still applied by the owner so a
    calibrated no-output publication is recorded.
    """
    if mood_tags is None and not shares:
        return None
    tiers: dict[str, tuple[str, ...]] = {}
    for tag in mood_tags or ():
        normalized = tag.name if tag.name.startswith("nom:") else f"nom:{tag.name}"
        tiers[normalized] = tuple(str(value) for value in tag.values)
    return MoodAssignments(
        strict=tiers.get("nom:mood-strict", ()),
        regular=tiers.get("nom:mood-regular", ()),
        loose=tiers.get("nom:mood-loose", ()),
        shares=tuple((shares or {}).items()),
    )


def _parse_tag_key_components(tag_key: str) -> tuple[str, str, str] | None:
    """Parse a tag key into (backbone, head_date, label).

    Tag format: label_framework_embedder{date}_head{date}
    Returns None if parsing fails.
    """
    parts = tag_key.split("_")
    if len(parts) < 4:
        logger.warning(f"[calibration] Cannot parse tag key: {tag_key}")
        return None
    head_part = parts[-1]
    if len(head_part) < 8 or not head_part[-8:].isdigit():
        logger.warning(f"[calibration] Cannot find head date in tag key: {tag_key}")
        return None
    head_date = head_part[-8:]
    label = head_part[:-8] if len(head_part) > 8 else parts[0]
    embedder_part = parts[-2]
    backbone = None
    for i in range(len(embedder_part) - 7):
        if embedder_part[i : i + 2] == "20" and embedder_part[i : i + 8].isdigit():
            backbone = embedder_part[:i]
            break
    if not backbone:
        logger.warning(f"[calibration] Cannot extract backbone from: {embedder_part}")
        return None
    return (backbone, head_date, label)


def save_calibration_sidecars(
    calibration_data: dict[str, Any], models_dir: str, version: int = 1
) -> SaveCalibrationSidecarsResult:
    """Save calibration data as JSON sidecars next to model files.

    Parses versioned tag keys to determine which model (embedder + head) generated each tag,
    then saves calibration data as <model>-calibration-v{version}.json sidecars.

    Args:
        calibration_data: Calibration data dict with "calibrations" key mapping labels to {p5, p95}
        models_dir: Path to models directory
        version: Calibration version number

    Returns:
        Summary of saved files with paths and tag counts

    """
    from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads_no_db

    logger.info("[calibration] Saving calibration sidecars")
    heads = discover_heads_no_db(models_dir)
    if not heads:
        msg = f"No heads found in {models_dir}"
        raise ValueError(msg)
    head_lookup = {}
    for head_info in heads:
        head_date = ""
        for label in head_info.labels:
            from nomarr.components.tagging.mood_labels_comp import normalize_tag_label

            norm_label = normalize_tag_label(label)
            key = (head_info.backbone, head_date, norm_label)
            head_lookup[key] = head_info
    model_calibrations: dict[str, dict[str, Any]] = {}
    calibrations = calibration_data.get("calibrations", {})
    for tag_key, calib_stats in calibrations.items():
        parsed = _parse_tag_key_components(tag_key)
        if not parsed:
            continue
        backbone, head_date, label = parsed
        lookup_key = (backbone, head_date, label)
        head_info_maybe = head_lookup.get(lookup_key)
        if head_info_maybe is None:
            logger.debug(
                f"[calibration] No head found for {tag_key} (backbone={backbone}, date={head_date}, label={label})"
            )
            continue
        head_info = head_info_maybe
        model_path = head_info.model_path
        model_dir = os.path.dirname(model_path)
        model_base = os.path.basename(model_path).rsplit(".", 1)[0]
        if model_path not in model_calibrations:
            model_calibrations[model_path] = {
                "model": model_base,
                "head_type": head_info.head_type,
                "backbone": head_info.backbone,
                "labels": {},
            }
        model_calibrations[model_path]["labels"][label] = calib_stats
    saved_files = {}
    for model_path, calib_data in model_calibrations.items():
        model_dir = os.path.dirname(model_path)
        model_base = os.path.basename(model_path).rsplit(".", 1)[0]
        calibration_filename = f"{model_base}-calibration-v{version}.json"
        calibration_path = os.path.join(model_dir, calibration_filename)
        library_size = calibration_data.get("library_size", 0)
        min_samples = calibration_data.get("min_samples", 1000)
        sidecar = {
            "calibration_version": version,
            "calibration_method": "minmax",
            "library_size": library_size,
            "min_samples": min_samples,
            "model": calib_data["model"],
            "head_type": calib_data["head_type"],
            "backbone": calib_data["backbone"],
            "labels": calib_data["labels"],
        }
        try:
            with open(calibration_path, "w", encoding="utf-8") as f:
                json.dump(sidecar, f, indent=2, ensure_ascii=False)
            saved_files[calibration_path] = {
                "labels": list(calib_data["labels"].keys()),
                "label_count": len(calib_data["labels"]),
            }
            logger.info(f"[calibration] Saved {calibration_path} ({len(calib_data['labels'])} labels)")
        except (OSError, TypeError) as e:
            logger.exception(f"[calibration] Failed to save {calibration_path}: {e}")
    logger.info(f"[calibration] Saved {len(saved_files)} calibration sidecars")
    total_labels: int = 0
    for file_data in saved_files.values():
        label_count: int = cast("int", file_data.get("label_count", 0))
        total_labels += label_count
    return SaveCalibrationSidecarsResult(
        saved_files=saved_files, total_files=len(saved_files), total_labels=total_labels
    )


def apply_minmax_calibration(raw_score: float, calibration: dict[str, Any]) -> float:
    """Apply min-max scale calibration to a raw model score.

    Normalizes raw score to [0, 1] range based on the model's empirical output distribution
    (5th and 95th percentiles). This makes scores from different models comparable without
    changing the semantic meaning or prevalence of tags.

    Formula: (raw - p5) / (p95 - p5), clamped to [0, 1]

    Args:
        raw_score: Raw model output score
        calibration: Calibration data with 'p5' and 'p95' parameters

    Returns:
        Calibrated score in [0, 1] range

    """
    p5 = calibration.get("p5")
    p95 = calibration.get("p95")
    if p5 is None or p95 is None:
        return raw_score
    if p95 <= p5:
        return raw_score
    scaled = (raw_score - p5) / (p95 - p5)
    clamped: float = max(0.0, min(1.0, scaled))
    return clamped


def apply_minmax_calibration_array(raw: np.ndarray, calibration: dict[str, Any] | None) -> np.ndarray:
    """:func:`apply_minmax_calibration` over a whole per-patch stream (same rules, vectorised)."""
    values = np.asarray(raw, dtype=np.float64)
    if calibration is None:
        return values
    p5 = calibration.get("p5")
    p95 = calibration.get("p95")
    if p5 is None or p95 is None or p95 <= p5:
        return values
    result: np.ndarray = np.clip((values - p5) / (p95 - p5), 0.0, 1.0)
    return result


def compute_calibration_def_hash(model_id: str, head_name: str, label: str) -> str:
    """Compute calibration definition hash from model metadata.

    Stable identifier for a calibration configuration. Changes when model or label changes.

    Args:
        model_id: Stable registered-model identity (RegisteredModel.id).
        head_name: Head name (e.g., "mood_happy")
        label: Label name (e.g., "happy", "male")

    Returns:
        MD5 hash of calibration definition

    """
    import hashlib

    calib_def_str = f"{model_id}:{head_name}:{label}"
    return hashlib.md5(calib_def_str.encode()).hexdigest()


def get_default_histogram_spec() -> dict[str, Any]:
    """Get default histogram specification for a head type.

    All heads use same histogram parameters:
    - lo = 0.0 (minimum calibrated value)
    - hi = 1.0 (maximum calibrated value)
    - bins = 10000 (fixed resolution)
    - bin_width = 0.0001 (computed: (hi - lo) / bins)

    This provides consistent, memory-bounded histogram computation
    regardless of head type (mood, genre, instrument, etc).

    Returns:
        {"lo": float, "hi": float, "bins": int}

    """
    return {"lo": 0.0, "hi": 1.0, "bins": 10000}


def get_sparse_histogram(
    db: Database,
    *,
    model_id: str,
    label: str,
    lo: float = 0.0,
    hi: float = 1.0,
    bins: int = 10000,
    output_index: int | None = None,
) -> list[dict[str, Any]]:
    """Query sparse histogram bins for one head output.

    Built from the head streams stored at ML analysis: each song's stream is
    pooled (``pool_output_stream``) into the same raw value that applying
    calibration rescales. Calibration changes therefore take effect without
    rescanning.

    Args:
        db: Database instance.
        model_id: Stable registered-model identity (e.g., a 16-hex model key).
        label: Output label (e.g. ``"Happy"``); selects the output when
            ``output_index`` is not given.
        lo: Lower bound of data range. Defaults to 0.0.
        hi: Upper bound of data range. Defaults to 1.0.
        bins: Number of histogram bins. Defaults to 10000.
        output_index: The label's position in the head's outputs; authoritative
            when given, as in tag reconstruction.

    Returns:
        Sparse histogram bins as ``[{"min_val": float, "count": int,
        "underflow_count": int, "overflow_count": int}, ...]``.
        Returns an empty list when the model or output does not exist or no
        song has a stream for it.

    """
    if db.ml.get_model(model_id) is None:
        return []

    outputs = db.ml.list_model_outputs(model_id)
    if output_index is not None:
        matching = [output for output in outputs if output.output_index == output_index]
    else:
        matching = [output for output in outputs if output.label == label]
    if not matching:
        return []

    # Bin rule from the original histogram design (955b7ff8): out-of-range values
    # are clamped into the first/last bin and flagged there as underflow/overflow;
    # per-bin flags sum to the totals derive_percentiles_from_sparse_histogram uses.
    bin_width = (hi - lo) / bins
    max_bin = bins - 1
    _raw_bins: dict[int, list[int]] = {}
    for output in matching:
        for values in db.ml.list_output_stream_values(output.output_id):
            value = pool_output_stream(values)
            bin_idx = min(max(int((value - lo) // bin_width), 0), max_bin)
            counts = _raw_bins.setdefault(bin_idx, [0, 0, 0])
            counts[0] += 1
            counts[1] += int(value < lo)
            counts[2] += int(value > hi)

    if not _raw_bins:
        return []

    sparse_bins: list[dict[str, Any]] = [
        {
            "min_val": round(lo + idx * bin_width, 4),
            "count": count,
            "underflow_count": underflow,
            "overflow_count": overflow,
        }
        for idx, (count, underflow, overflow) in sorted(_raw_bins.items())
    ]
    return sparse_bins


def derive_percentiles_from_sparse_histogram(
    sparse_bins: list[dict[str, Any]],
    lo: float = 0.0,
    hi: float = 1.0,
    p5_target: float = 0.05,
    p95_target: float = 0.95,
) -> dict[str, Any]:
    """Derive p5/p95 from sparse histogram (only non-zero bins).

    Args:
        sparse_bins: Histogram bins - list of {min_val: float, count: int, underflow_count: int, overflow_count: int}
        lo: Histogram lower bound (0.0)
        hi: Histogram upper bound (1.0)
        p5_target: 5th percentile threshold (0.05)
        p95_target: 95th percentile threshold (0.95)

    Returns:
        {p5: float, p95: float, n: int, underflow_count: int, overflow_count: int}

    Note:
        Approximation error bounded by bin_width.
        Exact quantiles are not a goal; bin-level precision is sufficient.

    """
    sorted_bins = sorted(sparse_bins, key=lambda x: x["min_val"])
    total_n = sum(b["count"] for b in sorted_bins)
    underflow_count = sum(b["underflow_count"] for b in sorted_bins)
    overflow_count = sum(b["overflow_count"] for b in sorted_bins)
    cumsum = underflow_count
    p5_value = None
    p95_value = None
    for bin_data in sorted_bins:
        min_val = bin_data["min_val"]
        count = bin_data["count"]
        cumsum += count
        if p5_value is None and cumsum >= total_n * p5_target:
            p5_value = min_val
        if p95_value is None and cumsum >= total_n * p95_target:
            p95_value = min_val
            break
    if p5_value is None:
        p5_value = lo
    if p95_value is None:
        p95_value = hi
    return {
        "p5": p5_value,
        "p95": p95_value,
        "n": total_n,
        "underflow_count": underflow_count,
        "overflow_count": overflow_count,
    }


def generate_calibration_from_histogram(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
    lo: float = 0.0,
    hi: float = 1.0,
    bins: int = 10000,
    output_index: int | None = None,
) -> dict[str, Any]:
    """Generate calibration for a single label using DB histogram query.

    Stateless, idempotent computation. Always computes from the current song-tag rows.

    Args:
        db: Database instance
        model_id: Stable registered-model identity (RegisteredModel.id).
        head_name: Head name for logging (e.g., "mood_happy")
        label: Label to match (e.g., "happy", "male", "arousal")
        lo: Lower bound of calibrated range (default 0.0)
        hi: Upper bound of calibrated range (default 1.0)
        bins: Number of uniform bins (default 10000)

    Returns:
        {p5: float, p95: float, n: int, underflow_count: int, overflow_count: int, histogram_bins: list[{val, count}]}

    """
    sparse_bins = get_sparse_histogram(
        db, model_id=model_id, label=label, lo=lo, hi=hi, bins=bins, output_index=output_index
    )
    if not sparse_bins:
        logger.warning(f"[calibration] No data for {model_id}:{head_name}:{label}")
        return {"p5": lo, "p95": hi, "n": 0, "underflow_count": 0, "overflow_count": 0, "histogram_bins": []}

    result = derive_percentiles_from_sparse_histogram(
        sparse_bins=sparse_bins, lo=lo, hi=hi, p5_target=0.05, p95_target=0.95
    )

    # Transform sparse_bins to storage format: [{val: float, count: int}]
    histogram_bins = [{"val": b["min_val"], "count": b["count"]} for b in sparse_bins]
    result["histogram_bins"] = histogram_bins

    logger.info(
        f"[calibration] {model_id}:{head_name}:{label} -> p5={result['p5']:.4f}, p95={result['p95']:.4f}, "
        f"n={result['n']}, bins={len(histogram_bins)}"
    )
    return result


def export_calibration_state_to_json(db: Database, output_path: str) -> dict[str, Any]:
    """Export all calibration states to a single JSON file.

    Exports the full calibration state set for backup or distribution.
    The JSON file can be imported into another Nomarr instance.

    Format v2 uses backbone + embedder_release_date instead of model_key.
    Model identity is resolved by matching these fields against ml_models.

    Args:
        db: Database instance
        output_path: Absolute path to output JSON file

    Returns:
        Dict with export summary: {"calibrations_exported": int, "path": str}

    Raises:
        IOError: If file cannot be written

    """
    logger.info(f"[calibration] Exporting calibration_state to {output_path}")
    calibrations = db.ml.list_calibration_states()
    all_models = db.ml.list_models()
    model_lookup: dict[str, RegisteredModel] = {m.id: m for m in all_models}

    export_data = []
    for calib in calibrations:
        model_info = model_lookup.get(calib.model_id)
        export_doc = {
            "backbone": model_info.backbone if model_info else "",
            "embedder_release_date": model_info.embedder_release_date if model_info else "",
            "head_name": calib.head_name,
            "label": calib.label,
            "calibration_def_hash": calib.calibration_def_hash,
            "histogram": calib.histogram,
            "histogram_bins": calib.histogram_bins,
            "p5": calib.p5,
            "p95": calib.p95,
            "n": calib.sample_count,
            "underflow_count": calib.underflow_count,
            "overflow_count": calib.overflow_count,
        }
        export_data.append(export_doc)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({"version": 2, "format": "nomarr_calibration_state", "calibrations": export_data}, f, indent=2)

    logger.info(f"[calibration] Exported {len(export_data)} calibrations to {output_path}")
    return {"calibrations_exported": len(export_data), "path": output_path}


def import_calibration_state_from_json(db: Database, input_path: str, overwrite: bool = False) -> dict[str, Any]:
    """Import calibration_state documents from a JSON file.

    Imports calibrations exported by export_calibration_state_to_json().
    Supports v2 format (backbone + embedder_release_date for model resolution).
    By default, skips calibrations that already exist (based on calibration_def_hash).

    Args:
        db: Database instance
        input_path: Absolute path to input JSON file
        overwrite: If True, overwrite existing calibrations. If False, skip existing.

    Returns:
        Dict with import summary: {"calibrations_imported": int, "skipped": int, "no_model": int}

    Raises:
        ValueError: If file format is invalid
        IOError: If file cannot be read

    """
    logger.info(f"[calibration] Importing calibration_state from {input_path}")
    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or data.get("format") != "nomarr_calibration_state":
        msg = "Invalid calibration export format"
        raise ValueError(msg)

    calibrations = data.get("calibrations", [])
    if not isinstance(calibrations, list):
        msg = "Invalid calibrations field in export file"
        raise ValueError(msg)

    # Build model lookup cache: (backbone, embedder_release_date) -> model_id
    all_models = db.ml.list_models()
    model_lookup: dict[tuple[str, str], str] = {}
    for model in all_models:
        key = (model.backbone, model.embedder_release_date)
        model_lookup[key] = model.id

    imported_count = 0
    skipped_count = 0
    no_model_count = 0

    for calib in calibrations:
        try:
            backbone = calib.get("backbone", "")
            embedder_release_date = calib.get("embedder_release_date", "")
            head_name = calib.get("head_name", "")
            label = calib.get("label", "")

            # Resolve model_id from backbone + embedder_release_date
            model_id = model_lookup.get((backbone, embedder_release_date))
            if not model_id:
                logger.warning(
                    f"[calibration] No model found for {backbone}/{embedder_release_date}, skipping {head_name}:{label}"
                )
                no_model_count += 1
                continue

            # Check if calibration already exists (model-scoped identity)
            existing = db.ml.get_calibration_state_view(model_id, head_name, label)
            calibration_def_hash = calib.get("calibration_def_hash", "")
            if existing and (not overwrite) and existing.calibration_def_hash == calibration_def_hash:
                logger.debug(f"[calibration] Skipping {head_name}:{label} (already exists)")
                skipped_count += 1
                continue

            db.ml.replace_calibration_state(
                CalibrationState(
                    model_id=model_id,
                    head_name=head_name,
                    label=label,
                    calibration_def_hash=calibration_def_hash,
                    histogram=calib.get("histogram", {}),
                    p5=float(calib.get("p5", 0.0)),
                    p95=float(calib.get("p95", 1.0)),
                    sample_count=int(calib.get("n", 0)),
                    underflow_count=int(calib.get("underflow_count", 0)),
                    overflow_count=int(calib.get("overflow_count", 0)),
                    histogram_bins=calib.get("histogram_bins"),
                )
            )
            logger.info(f"[calibration] Imported {head_name}:{label}")
            imported_count += 1

        except KeyError as e:
            logger.warning(f"[calibration] Skipping invalid calibration entry (missing {e})")
            skipped_count += 1
            continue
        except (OSError, RuntimeError) as e:
            logger.exception(f"[calibration] Failed to import calibration: {e}")
            skipped_count += 1
            continue

    logger.info(
        f"[calibration] Import complete: {imported_count} imported, {skipped_count} skipped, {no_model_count} no model"
    )
    return {"calibrations_imported": imported_count, "skipped": skipped_count, "no_model": no_model_count}


def compute_global_calibration_hash(calibration_states: list[CalibrationState]) -> str:
    """Compute global calibration version hash from all calibration states.

    This hash changes whenever any head's calibration changes (version bump,
    p5/p95 update, etc). Used to detect if files need recalibration.

    Note:
        Intentional algorithm change (2026-08-31): this previously sorted by a
        storage row ``id`` and hashed the JSONB ``state_data`` envelope. It now
        sorts by the stable semantic identity ``(model_id, head_name, label)``
        and hashes semantic calibration fields only, so a storage row-id
        change or a storage-envelope reshuffle can no longer alter the
        version hash.  Calibration validity/contents are fully determined by
        the identity plus ``calibration_def_hash`` and the p5/p95 percentiles.

    Args:
        calibration_states: Calibration states as domain values.

    Returns:
        MD5 hash representing the combined calibration version.

    """
    import hashlib

    sorted_states = sorted(
        calibration_states,
        key=lambda state: (state.model_id, state.head_name, state.label),
    )
    hash_parts = [
        f"{state.model_id}:{state.head_name}:{state.label}:{state.calibration_def_hash}:{state.p5}:{state.p95}"
        for state in sorted_states
    ]
    combined = "|".join(hash_parts)
    return hashlib.md5(combined.encode()).hexdigest()
