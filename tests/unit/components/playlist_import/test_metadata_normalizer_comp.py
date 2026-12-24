"""Metadata normalizer: credits are cut as credits only, apostrophes agree."""

import pytest

from nomarr.components.playlist_import.metadata_normalizer_comp import (
    normalize_artist,
    normalize_for_matching,
    normalize_title,
)

_SPEC = "20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil"


@pytest.mark.spec("20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br")
@pytest.mark.parametrize(
    "name",
    [
        "Alex Turner",
        "Max Richter",
        "Rex Orange County",
        "Hall & Oates",
        "With or Without You",
        "Love x Hate",
        "Dance with Me",
    ],
)
@pytest.mark.proves("Unbracketed 'with', 'x' and '&' belong to the name")
def test_words_inside_names_are_not_credits(name: str) -> None:
    assert normalize_for_matching(name).split()[0] == name.lower().split()[0]
    assert len(normalize_for_matching(name).split()) >= len(name.split()) - 1


@pytest.mark.spec("20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br")
@pytest.mark.proves("Unbracketed 'with', 'x' and '&' belong to the name")
def test_distinct_names_stay_distinct() -> None:
    assert normalize_artist("Max Richter") != normalize_artist("Max Cooper")
    assert normalize_title("Dance with Somebody") != normalize_title("Dance with Me")


@pytest.mark.spec("20261223-194624-playlist-matching-cuts-featuring-credits-and-with-is-a-credit-only-in-br")
@pytest.mark.parametrize(
    "title",
    [
        "Song (feat. A)",
        "Song feat. A",
        "Song ft. A",
        "Song featuring A B",
        "Song [ft A]",
        "Song (feat. A) [Remastered]",
        "Song (with A B)",
    ],
)
@pytest.mark.proves("a title or artist is cut at the whole words feat., ft. or featuring, in brackets or after a space")
def test_featuring_credits_are_cut(title: str) -> None:
    assert normalize_title(title) == "song"


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("title and artist read into one form")
def test_curly_and_straight_apostrophes_agree() -> None:
    assert normalize_title("Don\u2019t Stop Me Now") == normalize_title("Don't Stop Me Now") == "dont stop me now"
