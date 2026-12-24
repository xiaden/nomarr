"""The mood index: each song's mood as a whole and section by section, as the mood tags read it.

Blind mood duels compare mood read over the whole song with mood read by section, unseeded and
seeded. The index must give the whole-song score, the share exactly as the share computation gives
it, and section profiles that match songs whose moods lean the same way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_head_share_comp import head_mode, label_share
from nomarr.components.ml.segmentation.ml_mood_index_comp import (
    _HEAD_OF,
    MOOD_DIMS,
    assemble_mood_index,
    load_mood_index,
    save_mood_index,
    song_mood,
)
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
from nomarr.components.ml.segmentation.ml_segmentation_comp import Section
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

if TYPE_CHECKING:
    from pathlib import Path

D = len(MOOD_DIMS)
CUTOFFS = dict.fromkeys(MOOD_DIMS, 0.5)


def _song(n: int) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=f"s{n}.flac")


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
@pytest.mark.proves("section values from the same calibrated streams grouped by active musicnn sections")
def test_a_songs_whole_score_share_and_sections_follow_its_patches() -> None:
    # 20 patches: the first 10 happy (0.9), the last 10 not (0.1); every other dimension 0.3
    happy = np.r_[np.full(10, 0.9), np.full(10, 0.1)]
    calibrated = {d: (happy if d == "happy" else np.full(20, 0.3)) for d in MOOD_DIMS}
    usable = np.ones(20, dtype=bool)
    sections = [Section(0, 10, ()), Section(10, 20, ())]

    result = song_mood(calibrated, usable, sections, CUTOFFS)

    assert result is not None
    whole, share, section_scores, weights = result
    h = MOOD_DIMS.index("happy")
    assert whole[h] == pytest.approx(0.5)  # the whole-song reading averages the swing away
    assert section_scores[:, h].tolist() == pytest.approx([0.9, 0.1])  # sections keep it
    assert weights.tolist() == pytest.approx([0.5, 0.5])
    mode, own = head_mode(_HEAD_OF["happy"][0])
    tag = label_share(happy, usable, 0.5, mode=mode, embedding_sections=sections, own_threshold=own)
    assert tag is not None and share[h] == pytest.approx(tag.share)  # the same reading as the tags


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
@pytest.mark.proves("silent/unusable patches must not contribute")
def test_a_silent_song_or_a_missing_stream_gives_nothing() -> None:
    calibrated = {d: np.full(4, 0.5) for d in MOOD_DIMS}
    sections = [Section(0, 4, ())]
    assert song_mood(calibrated, np.zeros(4, dtype=bool), sections, CUTOFFS) is None
    calibrated["sad"] = np.full(3, 0.5)
    assert song_mood(calibrated, np.ones(4, dtype=bool), sections, CUTOFFS) is None


def _index(sections: list[np.ndarray]) -> tuple:
    keys = [_song(i) for i in range(len(sections))]
    weights = [np.full(len(s), 1 / len(s)) for s in sections]
    whole = np.array([s.mean(axis=0) for s in sections])
    share = (whole >= 0.5).astype(float)
    index = assemble_mood_index(keys, whole, share, np.full(D, 0.5), sections, weights, threshold=0.55, built_at_ms=1)
    return index, (sections, weights)


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
@pytest.mark.proves("Section profile similarity must account for section weights")
def test_section_profiles_match_songs_whose_moods_lean_the_same_way() -> None:
    rng = np.random.default_rng(0)
    base = rng.uniform(0.2, 0.8, size=(3, D))
    seed = base.copy()
    alike = base + rng.normal(0, 0.02, size=base.shape)  # the same shape, section by section
    other = base[::-1].copy()  # the same sections, in another order and mix
    other[:, MOOD_DIMS.index("happy")] = 1 - other[:, MOOD_DIMS.index("happy")]
    noise = [rng.uniform(0, 1, size=(3, D)) for _ in range(5)]
    index, _ = _index([seed, alike, other, *noise])
    lo, hi = int(index.profiles.offsets[0]), int(index.profiles.offsets[1])
    scores = index.profiles.scores(
        SongSections(index.profiles.vectors[lo:hi].astype(np.float32), index.profiles.weights[lo:hi])
    )
    assert scores[1] > scores[2] and scores[1] == max(scores[1:])


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.spec("20261222-023511-building-and-loading-a-mood-index-preserves-its-identity-rejects-incompa")
@pytest.mark.unit
@pytest.mark.proves("Building and loading a mood index preserves its format and threshold identity")
def test_a_saved_index_loads_with_the_same_scores_and_profiles(tmp_path: Path) -> None:
    rng = np.random.default_rng(1)
    index, raw = _index([rng.uniform(0, 1, size=(int(n), D)) for n in rng.integers(1, 5, size=6)])
    path = tmp_path / "moods-musicnn-0.55.npz"
    save_mood_index(path, index, raw)
    loaded = load_mood_index(path)
    assert loaded.keys == index.keys and loaded.threshold == 0.55
    assert np.allclose(loaded.whole, index.whole) and np.allclose(loaded.share, index.share)
    assert np.allclose(loaded.whole_profiles, index.whole_profiles, atol=1e-6)  # float32 rounding
    assert np.array_equal(loaded.profiles.offsets, index.profiles.offsets)
    assert np.allclose(loaded.profiles.vectors.astype(np.float32), index.profiles.vectors.astype(np.float32), atol=1e-3)


@pytest.mark.spec("20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped")
@pytest.mark.unit
@pytest.mark.proves("stored uncompressed and memory-mapped when the index is loaded")
def test_a_saved_mood_index_maps_its_arrays_and_holds_no_pickle(tmp_path: Path) -> None:
    from nomarr.components.ml.segmentation.ml_mood_index_comp import is_current_mood_index
    from nomarr.helpers.npz_mmap_helper import npz_member

    rng = np.random.default_rng(2)
    index, raw = _index([rng.uniform(0, 1, size=(int(n), D)) for n in rng.integers(1, 5, size=4)])
    path = tmp_path / "moods-musicnn-0.55.npz"
    save_mood_index(path, index, raw)

    with np.load(path, allow_pickle=False) as data:  # raises if any member is a pickled object array
        assert all(data[name] is not None for name in data.files)
    assert isinstance(npz_member(path, "section_scores"), np.memmap)
    assert is_current_mood_index(path)
    assert load_mood_index(path).keys == index.keys
