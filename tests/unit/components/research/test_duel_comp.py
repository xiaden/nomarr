"""Duel picks: the songs where the two methods disagree most, near the top of each ranking.

Each method's pick is, among its own best ``top`` songs, the one the other method ranks lowest
(absent from its ranking counts as lowest). The seed, the seed's recording and repeated recordings
never appear, and the picks differ.
"""

from __future__ import annotations

import pytest

from nomarr.components.research.duel_comp import pick_duel, pick_top_duel

RECORDING = {
    "seed": ("x", "seed"), "seed-live": ("x", "seed"), "s1": ("a", "1"), "s2": ("b", "2"),
    "s3": ("c", "3"), "w1": ("d", "1"), "w2": ("e", "2"), "both": ("f", "both"), "both-again": ("f", "both"),
}  # fmt: skip


def _rec(song: str) -> tuple[str, str]:
    return RECORDING[song]


@pytest.mark.spec("20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to")
@pytest.mark.proves("among its own top songs, the one with the largest drop from its own rank to the other method's")
@pytest.mark.unit
def test_each_pick_is_the_top_song_the_other_method_ranks_lowest() -> None:
    sections = ["seed", "both", "s1", "s2", "w1", "s3"]
    whole = ["seed-live", "both", "w1", "s2", "w2", "s1"]
    by_sections, by_whole = pick_duel(sections, whole, exclude="seed", recording=_rec, top=4)  # type: ignore[misc]

    # sections' top 4 (seed and its recording left out): both, s1, s2, w1; s3 is beyond `top`.
    # whole ranks them 0, 4, 2, 1: s1 is ranked lowest (gap 4 - 1 = 3).
    assert (by_sections.song, by_sections.rank_by_picker, by_sections.rank_by_other) == ("s1", 1, 4)
    # whole's top 4: both, w1, s2, w2; sections never ranks w2 (absent: the largest gap).
    assert (by_whole.song, by_whole.rank_by_other) == ("w2", None)


@pytest.mark.spec("20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed")
@pytest.mark.proves("The seed and its copies are left out of the result")
@pytest.mark.unit
def test_repeats_and_the_seeds_recording_are_never_picked_and_picks_differ() -> None:
    sections = ["seed-live", "both", "both-again", "w1"]
    whole = ["both-again", "w1", "both"]
    picks = pick_duel(sections, whole, exclude="seed", recording=_rec, top=3)
    assert picks is not None
    chosen = {picks[0].song, picks[1].song}
    assert "seed-live" not in chosen and len({_rec(s) for s in chosen}) == 2


@pytest.mark.spec("20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to")
@pytest.mark.proves("No duel exists for a seed when either method has no eligible pick")
@pytest.mark.unit
def test_rankings_with_a_single_shared_song_cannot_make_a_duel() -> None:
    assert pick_duel(["seed", "both"], ["both"], exclude="seed", recording=_rec, top=5) is None


@pytest.mark.spec("20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to")
@pytest.mark.proves("in a top duel it is each method's best song outside the other's top")
@pytest.mark.unit
def test_a_top_pick_is_each_methods_best_song_outside_the_others_top_depth() -> None:
    sections = ["seed", "both", "s1", "s2", "w1"]
    whole = ["both", "w1", "s2", "w2", "s1"]
    by_sections, by_whole = pick_top_duel(sections, whole, exclude="seed", recording=_rec, depth=3)  # type: ignore[misc]
    # whole's top 3: both, w1, s2. Sections' best outside it is s1 (its rank 1; whole's rank 4).
    assert (by_sections.song, by_sections.rank_by_picker, by_sections.rank_by_other) == ("s1", 1, 4)
    # sections' top 3: both, s1, s2. Whole's best outside it is w1 (rank 1; sections' rank 3).
    assert (by_whole.song, by_whole.rank_by_picker, by_whole.rank_by_other) == ("w1", 1, 3)


@pytest.mark.spec("20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to")
@pytest.mark.proves("No duel exists for a seed when either method has no eligible pick")
@pytest.mark.unit
def test_no_top_pick_when_one_method_has_nothing_outside_the_others_top() -> None:
    assert pick_top_duel(["seed", "both"], ["both", "w1"], exclude="seed", recording=_rec, depth=5) is None
