"""Rules both playlists follow, and how votes are counted.

Only the similarity may differ between the two playlists, so the playlist rules are shared, and the
verdict is an exact sign test over decided votes (ties left out).
"""

from __future__ import annotations

import pytest

from nomarr.components.research.compare_comp import ranked_playlist, sign_test_p, tally


@pytest.mark.spec("20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without")
@pytest.mark.unit
@pytest.mark.proves("A compared playlist is the best-ranked songs with no per-artist cap")
def test_a_playlist_is_the_best_ranked_songs_with_no_cap_per_artist() -> None:
    """An artist's songs are kept as ranked, however many there are; only the seed and repeated
    files are skipped.
    """
    ranked = [
        ("seed", "X", "s"), ("a1", "A", "1"), ("a2", "a ", "2"), ("a3", "A", "3"),
        ("a4", "A", "4"), ("a1", "A", "1"), ("b1", "B", "1"),
    ]  # fmt: skip
    assert ranked_playlist(ranked, length=5, exclude="seed") == ["a1", "a2", "a3", "a4", "b1"]


@pytest.mark.spec("20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without")
@pytest.mark.unit
@pytest.mark.proves("a short ranking gives a short playlist")
def test_a_short_ranking_gives_a_short_playlist() -> None:
    assert ranked_playlist([("a", "A", "x")], length=10, exclude="seed") == ["a"]


@pytest.mark.spec("20261221-073411-a-compared-playlist-is-the-best-ranked-songs-each-recording-once-without")
@pytest.mark.unit
@pytest.mark.proves("songs with no title are never matched as repeats")
def test_one_recording_appears_once_and_never_the_seeds_own() -> None:
    """Seen in a real pair: "Born Leader — Coach Party" twice (single and album files). Files of
    the same recording count once, and the seed's recording in another file is left out."""
    ranked = [
        ("seed-album", "Seed Band", "Run the Numbers"),  # the seed's own song, another file
        ("x1", "Coach Party", "Born Leader"),
        ("x2", "coach party", " born  leader"),  # same recording, other release
        ("x3", "Coach Party", "Shit Talk"),
        ("x4", "Other", ""),  # no title: never matched as a repeat
        ("x5", "Other", ""),
    ]
    result = ranked_playlist(ranked, length=10, exclude="seed", exclude_recording=("Seed Band", "run the numbers"))
    assert result == ["x1", "x3", "x4", "x5"]


@pytest.mark.spec("20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method")
@pytest.mark.unit
@pytest.mark.proves("The verdict is an exact two-sided sign test over decided votes")
def test_the_sign_test_is_exact() -> None:
    assert sign_test_p(0, 0) is None
    assert sign_test_p(5, 5) == 1.0
    assert sign_test_p(8, 2) == pytest.approx(0.109375)  # 2 * (1 + 10 + 45) / 1024
    assert sign_test_p(1, 9) == pytest.approx(0.021484375)  # 2 * 11 / 1024


@pytest.mark.spec("20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method")
@pytest.mark.unit
@pytest.mark.proves("votes are tallied per method (sections versus whole song), not per side")
def test_votes_are_counted_by_method_not_by_side() -> None:
    # (vote, side that held the sections playlist)
    t = tally([("a", "a"), ("b", "a"), ("b", "b"), ("same", "a"), ("skip", "b"), ("a", "b")])
    assert (t.sections, t.whole_song, t.same, t.skipped) == (2, 2, 1, 1)
    assert t.decided == 4
