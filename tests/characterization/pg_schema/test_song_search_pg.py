"""Library search filters, sorts and pages in the database."""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _tag(song, **values: str) -> list[SongTagAssignment]:
    return [
        SongTagAssignment(name=name, value=value, namespace="default", source="test") for name, value in values.items()
    ]


@pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
@pytest.mark.proves(
    "Results are ordered deterministically by artist, then album, then title, compared case-insensitively, with songs lacking a value sorting after those that have one"
)
def test_search_pages_matches_in_artist_album_title_order(db, seed_data) -> None:
    """Search results stay correct when a page is read without loading every song."""
    song1, song2, song3 = seed_data["song_identities"]
    db.library.replace_song_tags(song1, _tag(song1, artist="beta", album="b", title="Zed"))
    db.library.replace_song_tags(song2, _tag(song2, artist="Alpha", album="a", title="Two"))
    db.library.replace_song_tags(song3, _tag(song3, artist="alpha", album="a", title="One"))

    everything, total = db.library.search_song_page(limit=10)
    assert total == 3
    assert [c.identity for c in everything] == [song3, song2, song1]

    page, total = db.library.search_song_page(text="alp", limit=1, offset=1)
    assert total == 2
    assert [c.identity for c in page] == [song2]

    by_artist, total = db.library.search_song_page(artist="BETA", limit=10)
    assert (total, [c.identity for c in by_artist]) == (1, [song1])

    title_only, total = db.library.search_song_page(text="o", artist="alpha", limit=10)
    assert [c.identity for c in title_only] == [song3, song2]


@pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
@pytest.mark.proves(
    "Results are ordered deterministically by artist, then album, then title, compared case-insensitively, with songs lacking a value sorting after those that have one"
)
def test_search_filters_combine_and_untagged_songs_sort_last(db, seed_data) -> None:
    """Browsing sorts in one pass instead of with subqueries per song; filters still combine and a
    song with no tags still lists, last.
    """
    song1, song2, song3 = seed_data["song_identities"]
    db.library.replace_song_tags(song2, _tag(song2, artist="Alpha", album="Blue", title="Two"))
    db.library.replace_song_tags(song3, _tag(song3, artist="alpha", album="Red", title="One"))

    everything, total = db.library.search_song_page(limit=10)
    assert (total, [c.identity for c in everything]) == (3, [song2, song3, song1])

    by_album, total = db.library.search_song_page(album="red", limit=10)
    assert (total, [c.identity for c in by_album]) == (1, [song3])

    text_in_album, total = db.library.search_song_page(text="tw", album="blue", limit=10)
    assert (total, [c.identity for c in text_in_album]) == (1, [song2])

    none, total = db.library.search_song_page(text="zzz", limit=10)
    assert (total, none) == (0, [])


@pytest.mark.spec("20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally")
@pytest.mark.proves("Percent, underscore and backslash are ordinary characters in folder and tag searches.")
def test_search_text_is_matched_literally(db, seed_data) -> None:
    """Wildcards and a trailing backslash in the search box match themselves, not other songs."""
    song1, song2, _song3 = seed_data["song_identities"]
    db.library.replace_song_tags(song1, _tag(song1, artist="x", album="y", title="100% sure"))
    db.library.replace_song_tags(song2, _tag(song2, artist="x", album="y", title="100 sure"))

    percent, _ = db.library.search_song_page(text="100%", limit=10)
    underscore, _ = db.library.search_song_page(text="1_0", limit=10)
    trailing_backslash, total = db.library.search_song_page(text="sure\\", limit=10)

    assert len(percent) == 1
    assert underscore == []
    assert trailing_backslash == [] and total == 0
