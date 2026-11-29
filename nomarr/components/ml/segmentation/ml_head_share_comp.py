"""How much of a song a head's label covers: "this song is 40% happy".

The aim is a scalar per head, such as "this song is 38% happy", that is more accurate than one score for the
whole song. Heads segment differently from the embedding, and some (the male/female singer head) need no
segmentation, so each head is measured on its own.

Measured on 4,000 songs (scripts/segmentation_research/measure_heads.py, 2026-11-16):
- most heads follow the embedding's sections, so they are cut with them ("embedding");
- timbre, happy and party follow the embedding least and move as much as any head, so they
  are cut on their own calibrated score stream ("own"), at the threshold that gives about
  as many sections as the embedding;
- gender is read over the song's sung patches only, patch by patch ("vocal"): "x% female"
  is the share of sung moments that read female.

A section's score is the trimmed mean of its audible patches' calibrated scores. The share
is the part of the song's audible duration (or, for gender, of its sung duration) whose
score reaches the head's "regular" cut-off. Silent patches never count.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import numpy as np

from nomarr.components.ml.calibration.ml_calibration_comp import apply_minmax_calibration_array
from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_segmentation_comp import segment_scores, segment_stream, silence_mask
from nomarr.components.tagging.mood_labels_comp import normalize_tag_label
from nomarr.helpers.constants.head_shares import HEAD_SHARE_CLASSES
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from nomarr.components.ml.segmentation.ml_segmentation_comp import Section
    from nomarr.helpers.dataclasses.head_thresholds_dataclass import HeadThresholds
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.ml_dto import LoadedOutputStream
    from nomarr.persistence.db import Database

Mode = Literal["embedding", "own", "vocal"]

# Heads not listed use the embedding's sections. Own thresholds: measure_heads.py, 4,000 songs.
HEAD_SECTION_MODES: dict[str, tuple[Mode, float | None]] = {
    "timbre-discogs-effnet-1": ("own", 0.17),
    "mood_happy-msd-musicnn-1": ("own", 0.07),
    "mood_party-msd-musicnn-1": ("own", 0.046),
    "gender-msd-musicnn-1": ("vocal", None),
}
TRIM = 0.1
VOICE_HEAD = "voice_instrumental-msd-musicnn-1"
VOICE_INDEX = 1  # "voice" in the metadata; a patch is sung when its calibrated score reaches
VOCAL_CUTOFF = 0.5


def head_mode(head: str) -> tuple[Mode, float | None]:
    """How *head* is cut, and the own-stream threshold when it is cut on its own scores."""
    return HEAD_SECTION_MODES.get(head, ("embedding", None))


@dataclass(frozen=True)
class LabelShare:
    """One label's coverage of one song."""

    share: float  # part of the audible (gender: sung) duration at or above the cut-off
    mean: float  # duration-weighted mean of the section scores
    sections: int  # sections the share was read from (patches, for "vocal")


def trimmed_mean(values: np.ndarray) -> float:
    """The mean without the top and bottom ``TRIM`` share of the values."""
    ordered = np.sort(values)
    k = int(len(ordered) * TRIM)
    kept = ordered[k : len(ordered) - k] if len(ordered) - 2 * k > 0 else ordered
    return float(kept.mean())


def label_share(
    calibrated: np.ndarray,
    usable: np.ndarray,
    cutoff: float,
    *,
    mode: Mode,
    embedding_sections: list[Section] | None = None,
    own_threshold: float | None = None,
    vocal: np.ndarray | None = None,
) -> LabelShare | None:
    """Coverage of one label in one song, or ``None`` when nothing audible (or sung) remains.

    ``calibrated`` and ``usable`` (not silent) are per patch and aligned. ``embedding_sections``
    is required for ``"embedding"``, ``own_threshold`` for ``"own"``, ``vocal`` (sung patches)
    for ``"vocal"``.
    """
    scores = np.asarray(calibrated, dtype=np.float64).reshape(-1)
    if mode == "vocal":
        if vocal is None:
            msg = "vocal mode needs the sung patches"
            raise ValueError(msg)
        sung = scores[usable & vocal]
        if sung.size == 0:
            return None
        return LabelShare(float(np.mean(sung >= cutoff)), trimmed_mean(sung), int(sung.size))

    if mode == "embedding":
        if embedding_sections is None:
            msg = "embedding mode needs the embedding's sections"
            raise ValueError(msg)
        sections = embedding_sections
    else:
        if own_threshold is None:
            msg = "own mode needs its score threshold"
            raise ValueError(msg)
        sections = segment_scores(scores, own_threshold)

    sizes, values = [], []
    for section in sections:
        members = section.members(usable)
        if members.size:
            sizes.append(members.size)
            values.append(trimmed_mean(scores[members]))
    if not sizes:
        return None
    weights = np.asarray(sizes, dtype=np.float64) / float(sum(sizes))
    section_scores = np.asarray(values)
    return LabelShare(
        share=float(weights[section_scores >= cutoff].sum()),
        mean=float(weights @ section_scores),
        sections=len(sizes),
    )


@dataclass(frozen=True)
class PatchSections:
    """One song's audible patches and embedding sections on one backbone."""

    usable: np.ndarray  # not silent, per patch
    sections: list[Section]


def load_patch_sections(db: Database, song: SongIdentity, thresholds: Mapping[str, float]) -> dict[str, PatchSections]:
    """Each backbone's sections for *song* at its section threshold, from the stored stream."""
    result: dict[str, PatchSections] = {}
    for backbone, threshold in thresholds.items():
        stream = db.ml.get_embedding_stream(song, backbone)
        if stream is not None:
            result[backbone] = PatchSections(
                silence_mask(stream_loudness_db(stream)),
                segment_stream(stream_embeddings(stream), threshold),
            )
    return result


def song_head_shares(
    streams: Iterable[LoadedOutputStream],
    *,
    backbone_of: Mapping[str, str],
    sections: Mapping[str, PatchSections],
    calibrations: Mapping[tuple[str, str], dict[str, Any]],
    head_thresholds: Mapping[str, HeadThresholds],
) -> dict[str, int]:
    """One whole-percent share per head (``HEAD_SHARE_CLASSES``), keyed by its slug.

    Each head's chosen class is calibrated exactly as the mood tiers calibrate it,
    cut by the head's measured mode and read against the head's "regular" cut-off.
    A head is left out when its stream, backbone sections or (for gender) sung
    patches are missing or do not line up.
    """
    by_output = {(stream.head_name, stream.output_index): stream for stream in streams}

    def calibrated(stream: LoadedOutputStream) -> np.ndarray:
        key = (stream.head_name, normalize_tag_label(stream.label))
        return apply_minmax_calibration_array(np.asarray(stream.values), calibrations.get(key))

    voice = by_output.get((VOICE_HEAD, VOICE_INDEX))
    vocal = calibrated(voice) >= VOCAL_CUTOFF if voice is not None else None

    shares: dict[str, int] = {}
    for head, (index, slug) in HEAD_SHARE_CLASSES.items():
        stream = by_output.get((head, index))
        patches = sections.get(backbone_of.get(head, ""))
        if stream is None or patches is None:
            continue
        scores = calibrated(stream)
        if scores.shape != patches.usable.shape:
            continue
        mode, own = head_mode(head)
        if mode == "vocal" and (vocal is None or vocal.shape != scores.shape):
            continue
        cutoff = head_thresholds.get(head, DEFAULT_HEAD_THRESHOLDS).regular
        result = label_share(
            scores,
            patches.usable,
            cutoff,
            mode=mode,
            embedding_sections=patches.sections,
            own_threshold=own,
            vocal=vocal,
        )
        if result is not None:
            shares[slug] = round(100 * result.share)
    return shares
