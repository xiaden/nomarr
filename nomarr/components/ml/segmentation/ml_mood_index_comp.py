"""Each song's mood, as a whole and section by section, for the mood experiments.

Whole-song and section embeddings perform about the same, so segments are only better if the
segmented head scores tell songs apart. The blind test asks which song fits a mood playlist better,
unseeded, and seeded with a song whose mood the candidates should share.

For every processed song, from its stored musicnn head streams (calibrated exactly as the mood
tags are) and its musicnn sections (``load_patch_sections``):

- ``whole[i, d]``: the trimmed mean of the song's audible patches for mood dimension ``d``,
  the whole-song score;
- ``share[i, d]``: the part of the song whose section score reaches the head's "regular"
  cut-off, exactly as the ``nom:share-*`` tags (``label_share``);
- section profiles: each section's trimmed-mean score on every dimension, and its weight.

Dimensions are the musicnn heads' share classes except the sung-only gender head. Profiles
are compared like section embeddings: each vector minus the library's mean profile, then
scaled to unit length, so two songs match when their moods lean the same way. Nothing is
re-analysed. Cached as one ``.npz`` per section threshold.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.calibration.ml_calibration_comp import apply_minmax_calibration_array
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_calibration_lookup, load_head_thresholds
from nomarr.components.ml.inference.ml_output_stream_store_comp import build_output_stream_lookup, fetch_output_streams
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.components.ml.segmentation.ml_head_share_comp import (
    head_mode,
    label_share,
    load_patch_sections,
    trimmed_mean,
)
from nomarr.components.ml.segmentation.ml_section_index_comp import processed_songs
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
from nomarr.components.tagging.mood_labels_comp import normalize_tag_label
from nomarr.helpers.constants.head_shares import HEAD_SHARE_CLASSES
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import OutdatedCacheError
from nomarr.helpers.npz_mmap_helper import npz_member, read_npz_meta
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from nomarr.persistence.db import Database

BACKBONE = "musicnn"
MOOD_DIMS: tuple[str, ...] = ("danceable", "aggressive", "happy", "party", "relaxed", "sad", "vocals")
PLAYLIST_MOODS: tuple[str, ...] = ("happy", "sad", "aggressive", "relaxed", "party", "danceable")
MOOD_INDEX_FORMAT = 2  # 2: arrays memory-mapped, song paths in the JSON meta (no pickle); older files are rebuilt
_HEAD_OF: dict[str, tuple[str, int]] = {slug: (head, index) for head, (index, slug) in HEAD_SHARE_CLASSES.items()}


def mood_index_file(cache_dir: Path, threshold: float) -> Path:
    """The cache file for the mood index at one musicnn section threshold."""
    return cache_dir / f"moods-{BACKBONE}-{threshold:.2f}.npz"


@dataclass(frozen=True)
class MoodIndex:
    """Mood scores and section profiles of every indexed song, in ``keys`` order."""

    keys: list[SongIdentity]
    whole: np.ndarray  # [songs, dims] whole-song score
    share: np.ndarray  # [songs, dims] share of the song in the class (0-1)
    cutoff: np.ndarray  # [dims] the "regular" cut-off each dimension's share reads against
    profiles: SectionIndex  # sections' centred, unit-length profiles, for two-way matching
    whole_profiles: np.ndarray  # [songs, dims] centred, unit-length whole-song profiles
    threshold: float
    built_at_ms: int

    def dim(self, mood: str) -> int:
        return MOOD_DIMS.index(mood)


def _unit(rows: np.ndarray, centre: np.ndarray) -> np.ndarray:
    centred = rows - centre
    norms = np.linalg.norm(centred, axis=1, keepdims=True)
    unit: np.ndarray = (centred / np.maximum(norms, 1e-9)).astype(np.float32)
    return unit


def assemble_mood_index(
    keys: list[SongIdentity],
    whole: np.ndarray,
    share: np.ndarray,
    cutoff: np.ndarray,
    section_scores: list[np.ndarray],
    section_weights: list[np.ndarray],
    *,
    threshold: float,
    built_at_ms: int,
) -> MoodIndex:
    """A :class:`MoodIndex` from raw per-song arrays (profiles centred on the library's mean)."""
    stacked = np.concatenate(section_scores) if section_scores else np.zeros((0, len(MOOD_DIMS)))
    weights = np.concatenate(section_weights) if section_weights else np.zeros(0)
    centre: np.ndarray = (
        (weights[:, None] * stacked).sum(axis=0) / max(float(weights.sum()), 1e-9)
        if weights.size
        else np.zeros(len(MOOD_DIMS))
    )
    profiles = SectionIndex(
        keys,
        [
            SongSections(_unit(s, centre), w.astype(np.float32))
            for s, w in zip(section_scores, section_weights, strict=True)
        ],
    )
    return MoodIndex(
        keys=keys,
        whole=whole.astype(np.float32),
        share=share.astype(np.float32),
        cutoff=cutoff.astype(np.float32),
        profiles=profiles,
        whole_profiles=_unit(whole, whole.mean(axis=0)) if len(keys) else whole.astype(np.float32),
        threshold=threshold,
        built_at_ms=built_at_ms,
    )


def song_mood(
    calibrated: dict[str, np.ndarray], usable: np.ndarray, sections: list, cutoffs: dict[str, float]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
    """``(whole, share, section scores, section weights)`` for one song, or ``None``.

    ``calibrated`` maps every dimension to its per-patch calibrated scores, aligned with
    ``usable`` (not silent) and the embedding ``sections``.
    """
    if not usable.any() or any(calibrated[d].shape != usable.shape for d in MOOD_DIMS):
        return None
    whole = np.array([trimmed_mean(calibrated[d][usable]) for d in MOOD_DIMS])
    share = np.zeros(len(MOOD_DIMS))
    for j, dim in enumerate(MOOD_DIMS):
        mode, own = head_mode(_HEAD_OF[dim][0])
        result = label_share(
            calibrated[dim], usable, cutoffs[dim], mode=mode, embedding_sections=sections, own_threshold=own
        )
        share[j] = result.share if result is not None else 0.0
    rows, sizes = [], []
    for section in sections:
        members = section.members(usable)
        if members.size:
            rows.append([trimmed_mean(calibrated[d][members]) for d in MOOD_DIMS])
            sizes.append(members.size)
    if not rows:
        return None
    weights = np.asarray(sizes, dtype=np.float64) / float(sum(sizes))
    return whole, share, np.asarray(rows), weights


def build_mood_index(
    db: Database,
    models_dir: str,
    threshold: float,
    *,
    progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[MoodIndex, tuple[list[np.ndarray], list[np.ndarray]]]:
    """Every processed song's musicnn head streams and sections as a :class:`MoodIndex`.

    Also returns the raw section scores and weights, which :func:`save_mood_index` stores.
    """
    heads = discover_heads(models_dir, db)
    lookup = build_output_stream_lookup(db, heads)
    calibrations = load_calibration_lookup(db)
    thresholds = load_head_thresholds(db)
    cutoffs = {d: thresholds.get(_HEAD_OF[d][0], DEFAULT_HEAD_THRESHOLDS).regular for d in MOOD_DIMS}
    wanted = {_HEAD_OF[d]: d for d in MOOD_DIMS}

    songs = processed_songs(db)
    keys: list[SongIdentity] = []
    wholes, shares, section_scores, section_weights = [], [], [], []
    for done, song in enumerate(songs, start=1):
        if should_stop is not None and should_stop():
            raise InterruptedError("Mood index build cancelled")
        patches = load_patch_sections(db, song, {BACKBONE: threshold}).get(BACKBONE)
        if patches is not None:
            calibrated: dict[str, np.ndarray] = {}
            for record in fetch_output_streams(db, song):
                meta = lookup.get(record.output_id)
                if meta is None or record.output_index is None:
                    continue
                dim = wanted.get((meta[0], record.output_index))
                if dim is not None:
                    key = (meta[0], normalize_tag_label(meta[1]))
                    calibrated[dim] = apply_minmax_calibration_array(np.asarray(record.values), calibrations.get(key))
            if len(calibrated) == len(MOOD_DIMS):
                result = song_mood(calibrated, patches.usable, patches.sections, cutoffs)
                if result is not None:
                    keys.append(song)
                    wholes.append(result[0])
                    shares.append(result[1])
                    section_scores.append(result[2])
                    section_weights.append(result[3])
        if progress is not None and (done % 250 == 0 or done == len(songs)):
            progress(done, len(songs))
    index = assemble_mood_index(
        keys,
        np.asarray(wholes).reshape(-1, len(MOOD_DIMS)),
        np.asarray(shares).reshape(-1, len(MOOD_DIMS)),
        np.array([cutoffs[d] for d in MOOD_DIMS]),
        section_scores,
        section_weights,
        threshold=threshold,
        built_at_ms=now_ms().value,
    )
    return index, (section_scores, section_weights)


def save_mood_index(path: Path, index: MoodIndex, raw_sections: tuple[list[np.ndarray], list[np.ndarray]]) -> None:
    """Write *index* (with its raw section scores, so a load can re-centre them) atomically, uncompressed."""
    scores, weights = raw_sections
    libraries = sorted({k.library.library_uuid for k in index.keys})
    library_ids = {uuid: i for i, uuid in enumerate(libraries)}
    meta = {
        "format": MOOD_INDEX_FORMAT,
        "threshold": index.threshold,
        "built_at_ms": index.built_at_ms,
        "dims": list(MOOD_DIMS),
        "libraries": libraries,
        "song_paths": [k.normalized_path for k in index.keys],
    }
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(
        tmp,
        whole=index.whole,
        share=index.share,
        cutoff=index.cutoff,
        section_scores=np.concatenate(scores) if scores else np.zeros((0, len(MOOD_DIMS))),
        section_weights=np.concatenate(weights) if weights else np.zeros(0),
        counts=np.array([s.shape[0] for s in scores], dtype=np.int64),
        song_library=np.array([library_ids[k.library.library_uuid] for k in index.keys], dtype=np.int32),
        meta=np.array(json.dumps(meta)),
    )
    os.replace(tmp, path)


def is_current_mood_index(path: Path) -> bool:
    """Whether *path* is a mood index file :func:`load_mood_index` would accept (reads only its meta)."""
    meta = read_npz_meta(path)
    return meta is not None and meta.get("format") == MOOD_INDEX_FORMAT and tuple(meta.get("dims", ())) == MOOD_DIMS


def load_mood_index(path: Path) -> MoodIndex:
    """Read an index written by :func:`save_mood_index`; its numeric arrays are memory-mapped.

    Raises:
        FileNotFoundError: no index at *path*.
        OutdatedCacheError: another format version, or other dimensions (rebuild it).

    """
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["meta"]))
        if meta.get("format") != MOOD_INDEX_FORMAT or tuple(meta.get("dims", ())) != MOOD_DIMS:
            msg = f"Mood index {path.name} is from another version; rebuild it"
            raise OutdatedCacheError(msg)
        libraries = [LibraryIdentity(library_uuid=uuid) for uuid in meta["libraries"]]
        keys = [
            SongIdentity(library=libraries[int(lib)], normalized_path=str(p))
            for lib, p in zip(data["song_library"], meta["song_paths"], strict=True)
        ]
        offsets = np.concatenate([[0], np.cumsum(data["counts"])]).astype(np.int64)
    flat, flat_w = npz_member(path, "section_scores"), npz_member(path, "section_weights")
    scores = [flat[offsets[i] : offsets[i + 1]] for i in range(len(keys))]
    weights = [flat_w[offsets[i] : offsets[i + 1]] for i in range(len(keys))]
    return assemble_mood_index(
        keys,
        npz_member(path, "whole"),
        npz_member(path, "share"),
        npz_member(path, "cutoff"),
        scores,
        weights,
        threshold=float(meta["threshold"]),
        built_at_ms=int(meta["built_at_ms"]),
    )
