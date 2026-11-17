"""Section similarity by optimal transport.

The two songs' sections are weighted against each other (transport with capacities) so that a large portion of
song A matching a small portion of song B gets no unfair advantage.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy.optimize import linprog

from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
from nomarr.components.ml.segmentation.ml_section_transport_comp import transport_scores, transport_similarity

X, Y, Z, W = np.eye(4, dtype=np.float32)


def _song(vectors: list[np.ndarray], weights: list[float]) -> SongSections:
    return SongSections(np.stack(vectors).astype(np.float32), np.asarray(weights, dtype=np.float32))


def _as_batch(*songs: SongSections) -> tuple[np.ndarray, np.ndarray]:
    width = max(s.vectors.shape[0] for s in songs)
    vectors = np.zeros((len(songs), width, songs[0].vectors.shape[1]), np.float32)
    weights = np.zeros((len(songs), width))
    for i, s in enumerate(songs):
        vectors[i, : len(s.weights)] = s.vectors
        weights[i, : len(s.weights)] = s.weights
    return vectors, weights


@pytest.mark.unit
def test_a_large_part_cannot_ride_on_a_small_matching_part() -> None:
    """The seed is 90% X and 10% Y. Song P has the same two sounds the other way round:
    10% X, 90% Y. The cheap two-way best match calls P a perfect match, because every section
    finds an identical section somewhere, however small. Transport cannot send the seed's 90%
    of X onto P's 10% of X: the other 80% must land on Y. Song Q, 60% X and 40% unrelated W,
    shares more of the seed's actual makeup, and transport ranks it above P."""
    seed = _song([X, Y], [0.9, 0.1])
    p = _song([X, Y], [0.1, 0.9])
    q = _song([X, W], [0.6, 0.4])

    cheap = SectionIndex(["p", "q"], [p, q]).scores(seed)
    assert cheap[0] == pytest.approx(1.0)  # the unfair advantage: proportions are ignored
    assert cheap[0] > cheap[1]

    transport = transport_similarity(seed, *_as_batch(p, q))
    assert transport[0] == pytest.approx(0.2, abs=0.01)  # only 10% X->X and 10% Y->Y line up
    assert transport[1] == pytest.approx(0.6, abs=0.01)
    assert transport[1] > transport[0]


@pytest.mark.unit
def test_a_song_is_fully_similar_to_itself() -> None:
    rng = np.random.default_rng(1)
    v = rng.normal(size=(6, 16)).astype(np.float32)
    song = _song(list(v / np.linalg.norm(v, axis=1, keepdims=True)), [0.1, 0.2, 0.3, 0.15, 0.15, 0.1])
    assert transport_similarity(song, *_as_batch(song))[0] == pytest.approx(1.0, abs=0.01)


def _exact(seed: SongSections, other: SongSections) -> float:
    cos = seed.vectors @ other.vectors.T
    k, m = cos.shape
    rows = np.zeros((k + m, k * m))
    for i in range(k):
        rows[i, i * m : (i + 1) * m] = 1
    for j in range(m):
        rows[k + j, j::m] = 1
    result = linprog(
        -cos.ravel(), A_eq=rows, b_eq=np.concatenate([seed.weights, other.weights]), bounds=(0, None), method="highs"
    )
    return float(-result.fun)


@pytest.mark.unit
def test_it_matches_exact_transport_on_random_songs() -> None:
    """Entropic transport (epsilon 0.02) against an exact linear-programming solution."""
    rng = np.random.default_rng(7)

    def random_song(k: int) -> SongSections:
        v = rng.normal(size=(k, 12)).astype(np.float32)
        w = rng.random(k)
        return _song(list(v / np.linalg.norm(v, axis=1, keepdims=True)), list(w / w.sum()))

    seed = random_song(5)
    others = [random_song(int(k)) for k in rng.integers(1, 9, size=12)]
    got = transport_similarity(seed, *_as_batch(*others))
    want = np.array([_exact(seed, o) for o in others])
    assert np.max(np.abs(got - want)) < 0.02


@pytest.mark.unit
def test_scoring_through_the_index_matches_scoring_directly() -> None:
    rng = np.random.default_rng(3)
    songs = []
    for k in (1, 4, 2, 7, 3):
        v = rng.normal(size=(k, 8)).astype(np.float32)
        w = rng.random(k)
        songs.append(_song(list(v / np.linalg.norm(v, axis=1, keepdims=True)), list(w / w.sum())))
    index = SectionIndex(list(range(5)), songs)
    seed = songs[1]
    through_index = transport_scores(seed, index, np.array([4, 0, 3]), batch=2)
    direct = transport_similarity(seed, *_as_batch(songs[4], songs[0], songs[3]))
    assert np.allclose(through_index, direct, atol=2e-3)  # the index stores float16
