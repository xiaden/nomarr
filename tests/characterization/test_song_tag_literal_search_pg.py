"""Caller text in tag searches matches literally, and tag searches page in a stable order."""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.like_pattern_helper import escape_like

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _tags(**values: str) -> list[SongTagAssignment]:
    return [SongTagAssignment(name=n, value=v, namespace="default", source="test") for n, v in values.items()]


@pytest.mark.spec("20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally")
@pytest.mark.proves("Percent, underscore and backslash are ordinary characters in folder and tag searches.")
def test_percent_and_underscore_in_search_text_are_ordinary_characters(db, seed_data) -> None:
    first, second = seed_data["song_identities"][:2]
    db.library.replace_song_tags(first, _tags(title="100% Pure"))
    db.library.replace_song_tags(second, _tags(title="1000 Pure"))

    literal = db.library.find_songs_with_tag_pattern("title", f"%{escape_like('100%')}%")

    assert [s.normalized_path for s in literal] == [first.normalized_path]


@pytest.mark.spec("20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally")
@pytest.mark.proves("Percent, underscore and backslash are ordinary characters in folder and tag searches.")
def test_tag_name_prefix_with_underscore_is_literal(db, seed_data) -> None:
    first, second = seed_data["song_identities"][:2]
    db.library.replace_song_tags(first, _tags(a_b="x"))
    db.library.replace_song_tags(second, _tags(axb="y"))

    found = db.library.list_song_tags_for_songs([first, second], name_starts_with="a_b")

    assert [t.name for t in found[first]] == ["a_b"]
    assert not found.get(second)


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("returns every match or pages through them explicitly")
def test_paged_tag_search_covers_every_song_once(db, seed_data) -> None:
    songs = seed_data["song_identities"]
    for song in songs:
        db.library.replace_song_tags(song, _tags(genre="Rock"))
    identity = TagRef(name="genre", value="Rock")

    pages = [db.library.find_songs_with_tag(identity, limit=1, offset=i) for i in range(len(songs))]

    paths = [s.normalized_path for page in pages for s in page]
    assert sorted(paths) == sorted(s.normalized_path for s in songs)
    assert len(set(paths)) == len(paths)
