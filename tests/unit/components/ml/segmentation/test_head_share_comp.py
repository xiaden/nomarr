"""How much of a song a label covers ("this song is 40% happy").

Segment head scores give "this song is x% happy" or another scalar; heads are cut by the mode their
measurement supports (embedding sections, their own score stream, or sung patches only for gender). Silence
never counts.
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
@pytest.mark.unit
def test_a_song_happy_for_its_second_half_is_half_happy() -> None:
    result = label_share(SCORES, EVERYTHING, 0.75, mode="embedding", embedding_sections=HALVES)
    assert result is not None
    assert result.share == pytest.approx(0.5) and result.mean == pytest.approx(0.5) and result.sections == 2


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
def test_silence_does_not_count_toward_the_song() -> None:
    usable = EVERYTHING.copy()
    usable[:40] = False  # a long quiet intro inside the first section
    result = label_share(SCORES, usable, 0.75, mode="embedding", embedding_sections=HALVES)
    assert result is not None
    assert result.share == pytest.approx(50 / 60)  # 50 of the 60 audible patches are happy


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.unit
def test_own_mode_cuts_the_score_stream_itself() -> None:
    result = label_share(SCORES, EVERYTHING, 0.75, mode="own", own_threshold=0.2)
    assert result is not None
    assert result.share == pytest.approx(0.5) and result.sections == 2


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
def test_gender_is_read_over_sung_patches_only() -> None:
    female = np.r_[np.full(30, 0.9), np.full(70, 0.2)]
    sung = np.r_[np.ones(40, dtype=bool), np.zeros(60, dtype=bool)]  # 30 of 40 sung patches read female
    result = label_share(female, EVERYTHING, 0.75, mode="vocal", vocal=sung)
    assert result is not None
    assert result.share == pytest.approx(0.75) and result.sections == 40
    assert label_share(female, EVERYTHING, 0.75, mode="vocal", vocal=np.zeros(100, dtype=bool)) is None


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
def test_nothing_audible_gives_no_value() -> None:
    silent = np.zeros(100, dtype=bool)
    assert label_share(SCORES, silent, 0.75, mode="embedding", embedding_sections=HALVES) is None


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.unit
def test_the_measured_modes() -> None:
    assert head_mode("mood_happy-msd-musicnn-1") == ("own", 0.07)
    assert head_mode("timbre-discogs-effnet-1")[0] == "own"
    assert head_mode("gender-msd-musicnn-1")[0] == "vocal"
    assert head_mode("mood_relaxed-msd-musicnn-1") == ("embedding", None)


# -- one share per head, as calibration apply stores it --------------------------------- shares may replace
# the raw scores stored on tags; "be careful, as the classifier heads are not truely an independant score for
# happy/not_happy. not_happy is just happy inverted". So: one share per head, read from one chosen class.


def _stream(head: str, index: int, label: str, values: np.ndarray):
    from nomarr.helpers.dto.ml_dto import LoadedOutputStream

    return LoadedOutputStream(
        head_name=head, output_id=f"{head}:{index}", output_index=index, label=label, values=list(values)
    )


def _shares(streams, *, calibrations=None, backbone="musicnn"):
    from nomarr.components.ml.segmentation.ml_head_share_comp import PatchSections, song_head_shares

    return song_head_shares(
        streams,
        backbone_of={s.head_name: backbone for s in streams},
        sections={"musicnn": PatchSections(EVERYTHING, HALVES)},
        calibrations=calibrations or {},
        head_thresholds={},
    )


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.unit
def test_each_head_gives_one_share_read_from_its_chosen_class() -> None:
    """mood_relaxed's "Relaxed" is output 1; output 0 ("Not relaxed") is its inverse and is not read."""
    relaxed_second_half = SCORES
    streams = [
        _stream("mood_relaxed-msd-musicnn-1", 0, "Not relaxed", 1 - relaxed_second_half),
        _stream("mood_relaxed-msd-musicnn-1", 1, "Relaxed", relaxed_second_half),
    ]
    assert _shares(streams) == {"relaxed": 50}


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.unit
def test_shares_use_the_same_calibration_as_the_mood_tiers() -> None:
    from nomarr.components.ml.calibration.ml_calibration_comp import (
        apply_minmax_calibration,
        apply_minmax_calibration_array,
    )

    calibration = {"p5": 0.2, "p95": 0.4}
    raw = np.linspace(0, 1, 21)
    assert apply_minmax_calibration_array(raw, calibration) == pytest.approx(
        [apply_minmax_calibration(float(v), calibration) for v in raw]
    )
    # Raw 0.35 is under the regular cut-off as it is, but at or above it once calibrated.
    flat = np.full(100, 0.35)
    stream = [_stream("mood_sad-msd-musicnn-1", 1, "Sad", flat)]
    assert _shares(stream) == {"sad": 0}
    assert _shares(stream, calibrations={("mood_sad-msd-musicnn-1", "Sad"): {"p5": 0.1, "p95": 0.4}}) == {"sad": 100}


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
def test_gender_share_counts_only_sung_patches() -> None:
    sung = np.r_[np.ones(40), np.zeros(60)]  # voice output 1 = "Has vocals"
    high = np.r_[np.full(30, 0.9), np.full(70, 0.1)]
    streams = [
        _stream("voice_instrumental-msd-musicnn-1", 1, "Has vocals", sung),
        _stream("gender-msd-musicnn-1", 0, "High-pitch vocal", high),
    ]
    shares = _shares(streams)
    assert shares["high-pitch-vocal"] == 75  # 30 of the 40 sung patches
    # "vocals" is read per embedding section: the first half is 80% sung, so all of it counts.
    assert shares["vocals"] == 50


@pytest.mark.spec("20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-")
@pytest.mark.unit
def test_a_head_without_sections_on_its_backbone_is_left_out() -> None:
    streams = [_stream("timbre-discogs-effnet-1", 0, "Bright timbre", SCORES)]
    assert _shares(streams, backbone="effnet") == {}
