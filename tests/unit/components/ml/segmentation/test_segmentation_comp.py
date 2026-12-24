"""Song segmentation ported from the embedding research.

Songs are cut into sections (silence dropped; short stray runs counted but not used) as the basis
for section-level similarity and head analysis. The rule is the research's ``temporal_global``
segmentation; these tests hold the port to the research code.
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

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho")
@pytest.mark.proves(
    "short stray runs are absorbed into the surrounding section and counted but not used while longer runs split it"
)
def test_short_stray_runs_are_absorbed_and_long_ones_split() -> None:
    a, b = np.eye(4, dtype=np.float32)[0], np.eye(4, dtype=np.float32)[1]
    stream = np.stack([a] * 10 + [b] * 2 + [a] * 10 + [b] * 10)
    sections = segment_stream(stream, 0.5)
    assert [(s.start, s.end, s.absorbed) for s in sections] == [(0, 22, (10, 11)), (22, 32, ())]
    assert list(sections[0].members()) == list(range(10)) + list(range(12, 22))


@pytest.mark.spec("20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho")
@pytest.mark.proves("patches that are silent relative to the song's own level are dropped from members")
def test_silence_is_dropped_from_members_and_relative_to_the_song() -> None:
    levels = np.array([-12, -14, -13, -50, -90, -13], dtype=np.float32)
    usable = silence_mask(levels)
    assert usable.tolist() == [True, True, True, False, False, True]
    assert Section(0, 6, (2,)).members(usable).tolist() == [0, 1, 5]


@pytest.mark.spec("20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho")
@pytest.mark.proves("a section's representative is an observed patch at its centre (medoid), none when empty")
def test_medoid_is_an_observed_patch_at_the_centre() -> None:
    unit = unit_rows(np.array([[1, 0], [1, 0.1], [1, -0.1], [0, 1]], dtype=np.float32))
    assert medoid(unit, np.array([0, 1, 2])) == 0
    assert medoid(unit, np.array([], dtype=np.int64)) is None


@pytest.mark.spec("20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho")
@pytest.mark.proves("head score streams use the same rule")
def test_head_scores_are_cut_with_the_same_rule() -> None:
    scores = np.array([0.1] * 8 + [0.9, 0.95] + [0.1] * 8 + [0.8] * 8)
    sections = segment_scores(scores, 0.3)
    assert [(s.start, s.end, s.absorbed) for s in sections] == [(0, 18, (8, 9)), (18, 26, ())]


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.proves("Section profile similarity must account for section weights")
def test_section_similarity_rewards_shared_sections_without_favouring_long_songs() -> None:
    """The cheap two-way version of section similarity: a large part of one song matching a small
    part of another gets no unfair advantage.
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
