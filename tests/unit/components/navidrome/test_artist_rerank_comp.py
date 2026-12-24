"""Spec: one artist rule for every playlist and mix, rank-based re-ranking.

Re-ranking moves an artist's further songs down the list instead of capping them, in every playlist
type, with the step adjustable in Settings.

| Requirement | Test |
|---|---|
| Each song taken from an artist pushes that artist's next song back by the step | test_each_song_taken_pushes_the_artist_back_by_the_step |
| Nothing is dropped: one artist alone still fills the list | test_a_single_artist_still_fills_the_list |
| Step 0 keeps pure rank order | test_step_zero_keeps_rank_order |
| Unknown artists are never pushed back | test_unknown_artist_is_not_pushed_back |
| Lazy input is read only as far as needed | test_reads_lazily_up_to_limit |
| Step scales with list length, default 0.18 (9 places in 50); share 0 turns it off | test_step_is_a_share_of_the_list_length |
"""

import pytest

from nomarr.components.navidrome.artist_rerank_comp import (
    DEFAULT_ARTIST_REPEAT_STEP,
    artist_repeat_step,
    rerank_by_artist,
)


def _artist(item: tuple[str, int]) -> str:
    return item[0]


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves(
    "The second song moves to rank+step, the third to rank+2*step, ties going to the lower original rank, so one artist alone still fills the list."
)
@pytest.mark.unit
def test_each_song_taken_pushes_the_artist_back_by_the_step() -> None:
    # Ranks 0-3 by Big, then ranks 4.. by ten different artists; step 3.
    ranked = [("Big", i) for i in range(4)] + [(f"a{i}", 4 + i) for i in range(10)]

    picked = rerank_by_artist(ranked, _artist, 8, 3)

    # Big's 2nd song sits at 1 + 3 = 4 (wins the tie with rank 4), its 3rd at 2 + 6 = 8.
    assert picked == [
        ("Big", 0),
        ("Big", 1),
        ("a0", 4),
        ("a1", 5),
        ("a2", 6),
        ("a3", 7),
        ("Big", 2),
        ("a4", 8),
    ]


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves(
    "The second song moves to rank+step, the third to rank+2*step, ties going to the lower original rank, so one artist alone still fills the list."
)
@pytest.mark.unit
def test_a_single_artist_still_fills_the_list() -> None:
    ranked = [("Solo", i) for i in range(6)]

    assert rerank_by_artist(ranked, _artist, 4, 9) == ranked[:4]


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves("a share of 0 turns it off")
@pytest.mark.unit
def test_step_zero_keeps_rank_order() -> None:
    ranked = [("Big", 0), ("Big", 1), ("a", 2), ("Big", 3)]

    assert rerank_by_artist(ranked, _artist, 4, 0) == ranked


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves("Songs without an artist are never pushed back.")
@pytest.mark.unit
def test_unknown_artist_is_not_pushed_back() -> None:
    ranked = [("", i) for i in range(5)] + [("a", 5)]

    assert rerank_by_artist(ranked, _artist, 6, 5) == ranked


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves("The default step is a share of the list length")
@pytest.mark.unit
def test_step_is_a_share_of_the_list_length() -> None:
    assert DEFAULT_ARTIST_REPEAT_STEP == 0.18
    assert artist_repeat_step(50) == 9
    assert artist_repeat_step(25) == 4  # round(4.5) -> 4
    assert artist_repeat_step(3) == 1  # never below one place while on
    assert artist_repeat_step(50, 0) == 0
