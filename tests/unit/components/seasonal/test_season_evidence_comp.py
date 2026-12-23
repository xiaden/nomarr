"""Evidence for a song's season comes from genre tags, then title or album words, then sound; all of it is a suggestion.

The words are narrow on purpose: songs called "Santa Monica" or "Zombie" are not seasonal.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.components.seasonal.season_evidence_comp import sound_suggestions, tag_and_text_suggestions
from nomarr.helpers.constants.seasons import SOUND_MIN_MARKED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

pytestmark = pytest.mark.spec(
    "20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr"
)

_LIBRARY = LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000001")


def _song(name: str) -> SongIdentity:
    return SongIdentity(library=_LIBRARY, normalized_path=name)


def _found(**songs: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, str, str]]:
    result = tag_and_text_suggestions({_song(name): values for name, values in songs.items()})
    return {s.song.normalized_path: (s.season, s.source, s.reason) for s in result}


def test_a_seasonal_genre_tag_is_the_strongest_evidence() -> None:
    found = _found(
        a={"genre": ("Christmas Music",), "title": ("Plain Title",)},
        b={"genre": ("Holiday",)},
        c={"genre": ("Rock", "Halloween")},
        d={"genre": ("Christmas",), "title": ("Halloween Night",)},
    )
    assert found["a"] == ("christmas", "tag", 'genre "Christmas Music"')
    assert found["b"][:2] == ("christmas", "tag")  # a bare "holiday" is read as Christmas
    assert found["c"][:2] == ("halloween", "tag")
    assert found["d"][:2] == ("christmas", "tag")  # the tag beats the title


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
def test_look_alikes_and_other_songs_are_left_alone(title: str) -> None:
    assert _found(a={"title": (title,)}) == {}


def test_songs_without_evidence_make_no_suggestion() -> None:
    assert _found(a={}, b={"genre": ("Rock",), "title": ("Hello",), "album": ("Hi",)}) == {}


def _stub_db(vectors: dict[SongIdentity, list[float]], matches: list[SongIdentity]):
    calls: list[int] = []

    def get_song_vector(_backbone: str, song: SongIdentity):
        return SimpleNamespace(vector=vectors[song]) if song in vectors else None

    def search_similar_vectors(_backbone: str, centre, *, limit: int, **_kw):
        calls.append(limit)
        return tuple(SimpleNamespace(song=s, score=1.0 - i / 100) for i, s in enumerate(matches))

    return SimpleNamespace(
        ml=SimpleNamespace(get_song_vector=get_song_vector, search_similar_vectors=search_similar_vectors)
    ), calls


def test_sound_needs_enough_marked_songs_and_never_suggests_a_marked_one() -> None:
    marked = [_song(f"m{i}") for i in range(SOUND_MIN_MARKED)]
    vectors = {s: [1.0, 0.0] for s in marked}
    candidates = [_song("x1"), marked[0], _song("x2")]
    db, calls = _stub_db(vectors, candidates)
    found = sound_suggestions(db, season="christmas", marked=marked, backbone_id="effnet")  # type: ignore[arg-type]
    assert [s.song.normalized_path for s in found] == ["x1", "x2"]
    assert all(s.source == "sound" and s.score is not None for s in found)
    assert calls  # searched

    few_db, few_calls = _stub_db(vectors, candidates)
    assert sound_suggestions(few_db, season="christmas", marked=marked[:-1], backbone_id="effnet") == []  # type: ignore[arg-type]
    assert few_calls == []
