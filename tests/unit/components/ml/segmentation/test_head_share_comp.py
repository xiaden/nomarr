"""How much of a song a label covers ("this song is 40% happy").

Segment head scores give "this song is x% happy" or another scalar; heads are cut by the mode their
measurement supports (embedding sections, their own score stream, or sung patches only for gender).
Silence never counts.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_head_share_comp import head_mode, label_share
from nomarr.components.ml.segmentation.ml_segmentation_comp import Section

HALVES = [Section(0, 50, ()), Section(50, 100, ())]
SCORES = np.r_[np.full(50, 0.1), np.full(50, 0.9)]  # sad first half, happy second half
EVERYTHING = np.ones(100, dtype=bool)


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves(
    "A head's per-patch scores are cut by the embedding's sections, by the head's own sections, or for gender by the patches with singing."
)
@pytest.mark.unit
def test_a_song_happy_for_its_second_half_is_half_happy() -> None:
    result = label_share(SCORES, EVERYTHING, 0.75, mode="embedding", embedding_sections=HALVES)
    assert result is not None
    assert result.share == pytest.approx(0.5) and result.mean == pytest.approx(0.5) and result.sections == 2


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves("Silence never counts, and a song with nothing audible or sung has no share.")
@pytest.mark.unit
def test_silence_does_not_count_toward_the_song() -> None:
    usable = EVERYTHING.copy()
    usable[:40] = False  # a long quiet intro inside the first section
    result = label_share(SCORES, usable, 0.75, mode="embedding", embedding_sections=HALVES)
    assert result is not None
    assert result.share == pytest.approx(50 / 60)  # 50 of the 60 audible patches are happy


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves(
    "A head's per-patch scores are cut by the embedding's sections, by the head's own sections, or for gender by the patches with singing."
)
@pytest.mark.unit
def test_own_mode_cuts_the_score_stream_itself() -> None:
    result = label_share(SCORES, EVERYTHING, 0.75, mode="own", own_threshold=0.2)
    assert result is not None
    assert result.share == pytest.approx(0.5) and result.sections == 2


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves("or for gender by the patches with singing")
@pytest.mark.unit
def test_gender_is_read_over_sung_patches_only() -> None:
    female = np.r_[np.full(30, 0.9), np.full(70, 0.2)]
    sung = np.r_[np.ones(40, dtype=bool), np.zeros(60, dtype=bool)]  # 30 of 40 sung patches read female
    result = label_share(female, EVERYTHING, 0.75, mode="vocal", vocal=sung)
    assert result is not None
    assert result.share == pytest.approx(0.75) and result.sections == 40
    assert label_share(female, EVERYTHING, 0.75, mode="vocal", vocal=np.zeros(100, dtype=bool)) is None


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves("a song with nothing audible or sung has no share")
@pytest.mark.unit
def test_nothing_audible_gives_no_value() -> None:
    silent = np.zeros(100, dtype=bool)
    assert label_share(SCORES, silent, 0.75, mode="embedding", embedding_sections=HALVES) is None


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.proves("A label's share of a song is measured in the way each head was found to work best")
@pytest.mark.unit
def test_the_measured_modes() -> None:
    assert head_mode("mood_happy-msd-musicnn-1") == ("own", 0.07)
    assert head_mode("timbre-discogs-effnet-1")[0] == "own"
    assert head_mode("gender-msd-musicnn-1")[0] == "vocal"
    assert head_mode("mood_relaxed-msd-musicnn-1") == ("embedding", None)
