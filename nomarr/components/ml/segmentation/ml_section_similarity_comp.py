"""Song-to-song similarity from sections (first, cheap version).

Each song is reduced to its sections' representative patches (unit vectors)
and weights (share of the song's usable duration). Two songs score as the
two-way weighted best match: each section of A is matched to its most similar
section of B, weighted by A's section weights, and the same from B to A; the
two directions are averaged so a song cannot win simply by having more
sections. The planned replacement is optimal transport over the same weighted
sections, precomputed and stored per backbone.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nomarr.components.ml.segmentation.ml_segmentation_comp import medoid, segment_stream, silence_mask, unit_rows


@dataclass(frozen=True)
class SongSections:
    """A song's section representatives ``[k, dim]`` (unit length) and weights ``[k]`` summing to 1."""

    vectors: np.ndarray
    weights: np.ndarray


def song_sections(embeddings: np.ndarray, loudness_db: np.ndarray, threshold: float) -> SongSections | None:
    """Sections of one song's stream, or ``None`` when nothing usable remains (e.g. all silence)."""
    usable = silence_mask(loudness_db)
    unit = unit_rows(embeddings)
    vectors, sizes = [], []
    for section in segment_stream(embeddings, threshold):
        members = section.members(usable)
        centre = medoid(unit, members)
        if centre is not None:
            vectors.append(unit[centre])
            sizes.append(members.size)
    if not vectors:
        return None
    weights = np.asarray(sizes, dtype=np.float32)
    return SongSections(np.stack(vectors).astype(np.float32), weights / weights.sum())


class SectionIndex:
    """All songs' sections stacked for one backbone, scored against a seed in one matrix product."""

    def __init__(self, keys: list[str], sections: list[SongSections]) -> None:
        self.keys = keys
        self.vectors = np.concatenate([s.vectors for s in sections]) if sections else np.zeros((0, 1), np.float32)
        self.weights = np.concatenate([s.weights for s in sections]) if sections else np.zeros(0, np.float32)
        counts = np.array([s.vectors.shape[0] for s in sections], dtype=np.int64)
        self.owner = np.repeat(np.arange(len(sections)), counts)
        self.offsets = np.concatenate([[0], np.cumsum(counts)])

    def scores(self, seed: SongSections) -> np.ndarray:
        """Two-way weighted best-match similarity of the seed to every song, in ``keys`` order."""
        n = len(self.keys)
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        sims = seed.vectors @ self.vectors.T  # [seed sections, all sections]
        # seed -> song: for each seed section, its best match within each song
        best_for_seed = np.full((seed.vectors.shape[0], n), -np.inf, dtype=np.float32)
        np.maximum.at(best_for_seed.T, self.owner, sims.T)
        forward = seed.weights @ best_for_seed
        # song -> seed: each song section's best match among the seed's, weighted within its song
        backward = np.zeros(n, dtype=np.float32)
        np.add.at(backward, self.owner, sims.max(axis=0) * self.weights)
        return ((forward + backward) / 2).astype(np.float32)
