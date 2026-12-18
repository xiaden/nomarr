"""Song segmentation ported from the embedding research.

Songs are cut into sections (silence dropped; short stray runs counted but not used) as the basis for
section-level similarity and head analysis. The rule is the research's ``temporal_global`` segmentation; these
tests hold the port to the research code.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_segmentation_comp import (
    Section,
    medoid,
    segment_scores,
    segment_stream,
    silence_mask,
    unit_rows,
)


def _load_research():
    """The research implementation, loaded from its file (``scripts`` is not an installed package)."""
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[5] / "scripts/embedding_research/helpers/gram_segmentation.py"
    spec = importlib.util.spec_from_file_location("research_gram_segmentation", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module while it loads
    spec.loader.exec_module(module)
    return module


_research = _load_research()
derive_temporal_global_from_gram = _research.derive_temporal_global_from_gram
gram_from_stream = _research.gram_from_stream

pytestmark = pytest.mark.unit


def _song(seed: int, n: int = 160, dim: int = 24) -> np.ndarray:
    """A stream with a few distinct sections, short strays, and noise."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(5, dim)).astype(np.float32)
    labels = np.repeat(rng.integers(0, 5, size=8), n // 8)
    stream = centres[labels] + rng.normal(scale=0.35, size=(n, dim)).astype(np.float32)
    for at in rng.choice(n - 4, size=4, replace=False):
        stream[at : at + rng.integers(1, 4)] = rng.normal(size=dim) * 2
    return stream.astype(np.float32)


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("threshold_index", [20, 50, 70, 95, 120])
def test_cuts_match_the_research_implementation(seed: int, threshold_index: int) -> None:
    stream = _song(seed)
    gram, _ = gram_from_stream(stream)
    reference = derive_temporal_global_from_gram(gram, threshold_index)
    ours = segment_stream(stream, float(reference.threshold))
    assert [(s.start, s.end, s.absorbed) for s in ours] == [
        (s.start_idx, s.end_idx, s.absorbed_indices) for s in reference.segments
    ]


def test_short_stray_runs_are_absorbed_and_long_ones_split() -> None:
    a, b = np.eye(4, dtype=np.float32)[0], np.eye(4, dtype=np.float32)[1]
    stream = np.stack([a] * 10 + [b] * 2 + [a] * 10 + [b] * 10)
    sections = segment_stream(stream, 0.5)
    assert [(s.start, s.end, s.absorbed) for s in sections] == [(0, 22, (10, 11)), (22, 32, ())]
    assert list(sections[0].members()) == list(range(10)) + list(range(12, 22))


def test_silence_is_dropped_from_members_and_relative_to_the_song() -> None:
    levels = np.array([-12, -14, -13, -50, -90, -13], dtype=np.float32)
    usable = silence_mask(levels)
    assert usable.tolist() == [True, True, True, False, False, True]
    assert Section(0, 6, (2,)).members(usable).tolist() == [0, 1, 5]


def test_medoid_is_an_observed_patch_at_the_centre() -> None:
    unit = unit_rows(np.array([[1, 0], [1, 0.1], [1, -0.1], [0, 1]], dtype=np.float32))
    assert medoid(unit, np.array([0, 1, 2])) == 0
    assert medoid(unit, np.array([], dtype=np.int64)) is None


def test_head_scores_are_cut_with_the_same_rule() -> None:
    scores = np.array([0.1] * 8 + [0.9, 0.95] + [0.1] * 8 + [0.8] * 8)
    sections = segment_scores(scores, 0.3)
    assert [(s.start, s.end, s.absorbed) for s in sections] == [(0, 18, (8, 9)), (18, 26, ())]


def test_section_similarity_rewards_shared_sections_without_favouring_long_songs() -> None:
    """The cheap two-way version of section similarity: a large part of one song matching a small part of
    another gets no unfair advantage.
    """
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections

    eye = np.eye(4, dtype=np.float32)
    seed = SongSections(eye[[0, 1]], np.array([0.5, 0.5], dtype=np.float32))
    same = SongSections(eye[[0, 1]], np.array([0.5, 0.5], dtype=np.float32))
    half = SongSections(eye[[0, 2]], np.array([0.5, 0.5], dtype=np.float32))
    sprawling = SongSections(eye[[0, 1, 2, 3]], np.array([0.05, 0.05, 0.45, 0.45], dtype=np.float32))
    other = SongSections(eye[[2, 3]], np.array([0.5, 0.5], dtype=np.float32))
    index = SectionIndex(["same", "half", "sprawling", "other"], [same, half, sprawling, other])

    scores = dict(zip(index.keys, index.scores(seed), strict=True))

    assert scores["same"] == pytest.approx(1.0)
    assert scores["other"] == pytest.approx(0.0)
    assert scores["same"] > scores["half"] > scores["other"]
    # Containing both seed sections as small parts does not make a song as close as an exact match.
    assert scores["sprawling"] < scores["same"]


def test_the_section_index_scores_every_song_by_the_two_way_best_match_rule() -> None:
    """The index's chunked float16 scoring equals the rule computed song by song: the mean of
    (seed sections' best matches in the song, seed-weighted) and (the song's sections' best
    matches in the seed, song-weighted). Chunks smaller than one song's sections still keep
    every song whole. Also survives a save/load round trip."""
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections

    rng = np.random.default_rng(3)

    def song(k: int) -> SongSections:
        v = rng.normal(size=(k, 16)).astype(np.float32)
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        w = rng.random(k).astype(np.float32)
        return SongSections(v, w / w.sum())

    songs = [song(int(k)) for k in rng.integers(1, 9, size=40)]
    seed = song(5)

    def by_hand(other: SongSections) -> float:
        sims = seed.vectors @ other.vectors.T
        return float((seed.weights @ sims.max(axis=1) + other.weights @ sims.max(axis=0)) / 2)

    expected = np.array([by_hand(s) for s in songs])
    index = SectionIndex(list(range(40)), songs)
    index.CHUNK_SECTIONS = 7  # forces many chunks, some with a single song
    assert np.allclose(index.scores(seed), expected, atol=2e-3)  # float16 storage

    reloaded = SectionIndex.from_arrays(list(range(40)), *index.to_arrays())
    reloaded.CHUNK_SECTIONS = 7  # same chunking, so the same float32 sums in the same order
    assert np.array_equal(reloaded.scores(seed), index.scores(seed))


@pytest.mark.unit
def test_scoring_many_seeds_at_once_gives_each_seeds_own_scores() -> None:
    """to batched scoring for evaluations): scoring seeds in a batch must give exactly what scoring each seed
    alone gives, across chunk boundaries.
    """
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections

    rng = np.random.default_rng(7)

    def sections(k: int) -> SongSections:
        v = rng.normal(size=(k, 16)).astype(np.float32)
        w = rng.uniform(0.1, 1, size=k).astype(np.float32)
        return SongSections(v / np.linalg.norm(v, axis=1, keepdims=True), w / w.sum())

    songs = [sections(int(k)) for k in rng.integers(1, 9, size=120)]
    index = SectionIndex(list(range(120)), songs)
    index.CHUNK_SECTIONS = 37  # many chunks, each holding whole songs
    seeds = [songs[3], songs[50], sections(1), sections(12)]

    batched = index.scores_many(seeds)

    assert batched.shape == (4, 120)
    for row, seed in zip(batched, seeds, strict=True):
        assert np.allclose(row, index.scores(seed), atol=1e-5)
    assert index.scores_many([]).shape == (0, 120)
