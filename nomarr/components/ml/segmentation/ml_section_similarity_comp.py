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
from typing import Any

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
    """All songs' sections stacked for one backbone, scored against a seed in chunked matrix products.

    Section vectors are kept in float16 (half the memory: about 1 GB for effnet over a
    46k-song library) and widened to float32 one chunk at a time while scoring. Each
    song's sections are contiguous, so per-song maxima and sums are ``reduceat`` over
    the song offsets. Every song has at least one section.
    """

    CHUNK_SECTIONS = 65_536

    def __init__(self, keys: list[Any], sections: list[SongSections]) -> None:
        counts = np.array([s.vectors.shape[0] for s in sections], dtype=np.int64)
        dim = sections[0].vectors.shape[1] if sections else 1
        vectors = np.concatenate([s.vectors for s in sections]) if sections else np.zeros((0, dim), np.float32)
        weights = np.concatenate([s.weights for s in sections]) if sections else np.zeros(0, np.float32)
        self._set(keys, vectors, weights, counts)

    @classmethod
    def from_arrays(cls, keys: list[Any], vectors: np.ndarray, weights: np.ndarray, counts: np.ndarray) -> SectionIndex:
        """Rebuild an index saved with :meth:`to_arrays`."""
        index = cls.__new__(cls)
        index._set(keys, vectors, weights, np.asarray(counts, dtype=np.int64))
        return index

    def to_arrays(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(vectors float16 [sections, dim], weights float32 [sections], counts int64 [songs])``."""
        return self.vectors, self.weights, np.diff(self.offsets)

    def _set(self, keys: list[Any], vectors: np.ndarray, weights: np.ndarray, counts: np.ndarray) -> None:
        if len(keys) != counts.size or int(counts.sum()) != vectors.shape[0] or (counts.size and counts.min() < 1):
            msg = "SectionIndex needs one key and at least one section per song"
            raise ValueError(msg)
        self.keys = keys
        self.vectors = np.ascontiguousarray(vectors, dtype=np.float16)
        self.weights = np.ascontiguousarray(weights, dtype=np.float32)
        self.offsets = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)

    def scores(self, seed: SongSections) -> np.ndarray:
        """Two-way weighted best-match similarity of the seed to every song, in ``keys`` order."""
        n = len(self.keys)
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        seed_vectors = seed.vectors.astype(np.float32)
        best_for_seed = np.empty((seed_vectors.shape[0], n), dtype=np.float32)  # seed section x song
        backward = np.empty(n, dtype=np.float32)
        song_starts = self.offsets[:-1]
        first_song = 0
        while first_song < n:
            # whole songs per chunk, so reduceat never splits a song
            limit = self.offsets[first_song] + self.CHUNK_SECTIONS
            last_song = max(first_song + 1, int(np.searchsorted(self.offsets, limit, side="right")) - 1)
            last_song = min(last_song, n)
            lo, hi = int(self.offsets[first_song]), int(self.offsets[last_song])
            sims = seed_vectors @ self.vectors[lo:hi].astype(np.float32).T  # [seed sections, chunk sections]
            starts = song_starts[first_song:last_song] - lo
            # seed -> song: each seed section's best match within each song
            best_for_seed[:, first_song:last_song] = np.maximum.reduceat(sims, starts, axis=1)
            # song -> seed: each song section's best match among the seed's, weighted within its song
            backward[first_song:last_song] = np.add.reduceat(sims.max(axis=0) * self.weights[lo:hi], starts)
            first_song = last_song
        forward = seed.weights.astype(np.float32) @ best_for_seed
        return ((forward + backward) / 2).astype(np.float32)
