"""Evidence for a song's season: a genre the title or album backs, a well-known song, words alone, a genre alone.

The words are narrow on purpose: songs called "Santa Monica" or "Zombie" are not seasonal. A cover of a
Christmas song is still a Christmas song.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from nomarr.components.seasonal import holiday_songs_comp
from nomarr.components.seasonal.season_evidence_comp import season_suggestions
from nomarr.helpers.constants.seasons import SEASONS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

if TYPE_CHECKING:
    from collections.abc import Iterator


_LIST = {
    "christmas": {
        "songs": [
            {"title": "Carol of the Bells"},
            {"title": "River", "artist": "Joni Mitchell"},
            {"title": "(Everybody's Waitin' for) The Man with the Bag"},
        ],
        "albums": [{"title": "My Gift", "artist": "Carrie Underwood"}],
    },
    "halloween": {"songs": [{"title": "Thriller", "artist": "Michael Jackson"}], "albums": []},
    "valentines": {"songs": [{"title": "Speechless", "artist": "Dan + Shay"}], "albums": []},
}


@pytest.fixture(autouse=True)
def _short_list(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    path = tmp_path / "holiday_songs.json"
    path.write_text(json.dumps(_LIST))
    monkeypatch.setattr(holiday_songs_comp, "_LIST", path)
    holiday_songs_comp._index.cache_clear()
    yield
    holiday_songs_comp._index.cache_clear()


_LIBRARY = LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000001")


def _song(name: str) -> SongIdentity:
    return SongIdentity(library=_LIBRARY, normalized_path=name)


def _found(**songs: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, str, str]]:
    result = season_suggestions({_song(name): values for name, values in songs.items()})
    return {s.song.normalized_path: (s.season, s.source, s.reason) for s in result}


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("a genre that the title or album backs")
def test_a_seasonal_genre_that_the_title_or_album_backs_is_the_strongest_evidence() -> None:
    found = _found(
        a={"genre": ("Pop", "Christmas Music"), "title": ("Last Christmas",)},
        b={"genre": ("Holiday",), "title": ("Plain",), "album": ("A Very Backstreet Christmas",)},
        c={"genre": ("Christmas",), "title": ("Halloween Night",)},
    )
    assert found["a"] == ("christmas", "tag", 'genre "Christmas Music" and title "Last Christmas"')
    assert found["b"] == ("christmas", "tag", 'genre "Holiday" and album "A Very Backstreet Christmas"')
    assert found["c"] == ("halloween", "text", 'title "Halloween Night"')  # the title names the season, not the genre


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("and last a genre nothing backs, which scores 0")
def test_a_seasonal_genre_alone_is_the_weakest_evidence_and_says_so() -> None:
    """A country singer's every album can carry "Christmas Music"; so can a real Christmas album with a plain name."""
    songs = {
        _song("alone"): {"genre": ("Country", "Folk", "Christmas Music"), "title": ("Killin' Time",)},
        _song("sole"): {"genre": ("Halloween",)},
        _song("album"): {"album": ("Christmas Songs",)},
    }
    found = {s.song.normalized_path: s for s in season_suggestions(songs)}
    assert (found["alone"].season, found["alone"].source) == ("christmas", "genre")
    assert found["alone"].reason == 'only the genre "Christmas Music" (one of 3 genres); not in the title or album'
    assert (found["sole"].season, found["sole"].source) == ("halloween", "genre")
    assert "its only genre" in found["sole"].reason
    scores = {name: s.score for name, s in found.items()}
    assert scores["alone"] == scores["sole"] < scores["album"]


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("the list of well-known songs")
def test_a_well_known_song_is_found_whoever_plays_it() -> None:
    found = _found(
        cover={"title": ("Carol Of The Bells (Live) [feat. A Choir]",), "artist": ("A Metal Band",)},
        brackets={"title": ("(Everybody\u2019s Waitin\u2019 For) The Man With The Bag",), "artist": ("Kay Starr",)},
    )
    assert found["cover"] == ("christmas", "list", 'well-known Christmas song "Carol of the Bells"')
    assert found["brackets"][:2] == ("christmas", "list")


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves(
    "A well-known title that ordinary songs share counts only with its artist or a genre of the season."
)
def test_a_title_other_songs_share_needs_its_artist_or_a_genre_of_the_season() -> None:
    found = _found(
        same={"title": ("Thriller - Single Version",), "artist": ("Michael Jackson",)},
        other={"title": ("Thriller",), "artist": ("Fall Out Boy",)},
        guest={"title": ("Speechless",), "artist": ("Dan + Shay, Tori Kelly",)},
        tagged={"title": ("River",), "artist": ("Sam Smith",), "genre": ("Pop", "Christmas Music")},
    )
    assert found["same"][:2] == ("halloween", "list")
    assert "other" not in found
    assert found["guest"][:2] == ("valentines", "list")
    assert found["tagged"] == (
        "christmas",
        "list",
        'genre "Christmas Music" and the title of the well-known Christmas song "River"',
    )


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("the list of well-known songs")
def test_every_song_of_a_well_known_holiday_album_is_found() -> None:
    found = _found(
        a={"title": ("Let There Be Peace",), "album": ("My Gift (Special Edition)",), "artist": ("Carrie Underwood",)},
        b={"title": ("Track",), "album": ("My Gift",), "artist": ("Someone Else",)},
    )
    assert found == {"a": ("christmas", "list", 'well-known Christmas album "My Gift"')}


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves(
    "The list is components/seasonal/holiday_songs.json, built by scripts/tools/build_holiday_songs.py."
)
def test_the_shipped_list_has_songs_for_every_season() -> None:
    shipped = json.loads((Path(holiday_songs_comp.__file__).parent / "holiday_songs.json").read_text())
    assert shipped.keys() == SEASONS.keys()
    for season, parts in shipped.items():
        assert parts["songs"], season
        assert all(song["title"] and song.get("artist", "x") for song in parts["songs"]), season


@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("season words in the title or album as whole words")
def test_a_seasonal_word_in_the_title_or_album_is_a_suggestion_by_text() -> None:
    found = _found(
        a={"title": ("Last Christmas",)},
        b={"title": ("Plain",), "album": ("A Very Backstreet Christmas",)},
        c={"title": ("This Is Halloween (Nightmare Before Christmas)",)},
        d={"title": ("Sleigh Ride",)},
    )
    assert found["a"] == ("christmas", "text", 'title "Last Christmas"')
    assert found["b"] == ("christmas", "text", 'album "A Very Backstreet Christmas"')
    assert found["c"][0] == "halloween"  # the earliest seasonal word names the season
    assert found["d"][0] == "christmas"


@pytest.mark.parametrize(
    "title",
    ["Santa Monica", "Boogie Wonderland", "Zombie", "Vampire", "Snowman", "Christmasless Days", "Noelle"],
)
@pytest.mark.spec("20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr")
@pytest.mark.proves("Ambiguous words (Santa Monica, Zombie, Snowman, Wonderland) are not matched.")
def test_look_alikes_and_other_songs_are_left_alone(title: str) -> None:
    assert _found(a={"title": (title,)}) == {}
