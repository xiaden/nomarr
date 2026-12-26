"""The conversion record lives on the song row.

Spec: what a file was before conversion and why to re-acquire it are two song columns
(``conversion_source``, ``reacquire_reason``), never tags; the baseline creates them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.proves("The first source's description is stored once and stays through later conversions")
def test_record_is_stored_listed_and_cleared_on_the_song(db, seed_data) -> None:
    # Spec: set, read, list by reason and dismiss the record without touching the song's tags.
    first, second = seed_data["song_identities"][:2]
    db.library.set_conversion(first, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.set_conversion(second, source="flac 16-bit 44.1kHz", reacquire=None)

    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", "mp3 under 224k")
    # Spec: the songs with a record are listed in one read, so a restarted conversion can leave
    # out what an earlier run already did.
    assert db.library.list_assessed_sources(first.library) == {
        first.normalized_path: "mp3 128k 44.1kHz",
        second.normalized_path: "flac 16-bit 44.1kHz",
    }
    listed = db.library.list_reacquire(limit_albums=10)
    assert [(row.song.normalized_path, row.reason, row.source, row.total_songs) for row in listed] == [
        (first.normalized_path, "mp3 under 224k", "mp3 128k 44.1kHz", 1)
    ]
    # Spec: the listing carries the song's file path and its title/artist/album, so the
    # re-acquire page needs no per-song lookups.
    song = db.library.get_song(first)
    assert song is not None
    shown = {t.name: t.value for t in db.library.list_tags_for_song(first) if t.namespace == "default"}
    assert listed[0].path == song.path
    assert (listed[0].title, listed[0].artist, listed[0].album) == tuple(
        str(shown.get(k, "")) for k in ("title", "artist", "album")
    )
    assert not [t for t in db.library.list_tags_for_song(first) if "source" in t.name or "reacquire" in t.name]

    assert db.library.dismiss_reacquire(first) == [first]
    assert db.library.dismiss_reacquire(first) == []  # no flag any more, so nothing to dismiss
    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz; dismissed", None)


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("returns every match or pages through them explicitly")
def test_reacquire_list_pages_by_offset_and_reason(db, seed_data) -> None:
    """Spec: a reason of any size is walked page by page (one album a page here, the songs lying in the root) to its last song, and one reason can be asked for."""
    *songs, other = seed_data["song_identities"][:3]
    for song in songs:
        db.library.set_conversion(song, source="mp3 128k", reacquire="lowpass")
    db.library.set_conversion(other, source="mp3 96k", reacquire="mp3 under 224k")

    by_path = sorted(s.normalized_path for s in songs)
    pages = [
        [row.song.normalized_path for row in db.library.list_reacquire(1, offset=offset, reason="lowpass")]
        for offset in (0, 1, 2)
    ]
    assert pages == [by_path[:1], by_path[1:], []]
    # Spec: each row still carries the reason's full album count, so the list knows how far there is to go.
    assert {row.total_albums for row in db.library.list_reacquire(1, offset=1, reason="lowpass")} == {2}
    # Spec: without a reason, every reason gets its own page.
    assert {row.reason for row in db.library.list_reacquire(1)} == {"lowpass", "mp3 under 224k"}


@pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
@pytest.mark.proves("Percent, underscore and backslash are ordinary characters in searches")
def test_reacquire_list_can_be_searched_by_words_in_the_path_or_the_shown_tags(db, seed_data) -> None:
    """Spec: a search keeps the flagged songs holding every word, and totals and pages count only those."""
    first, second, unflagged = seed_data["song_identities"][:3]
    for song in (first, second):
        db.library.set_conversion(song, source="mp3 128k", reacquire="lowpass")
    db.library.set_conversion(unflagged, source="flac", reacquire=None)
    tags = {"title": "Perfect Strangers", "artist": "Jonas Blue", "genre": "House"}
    db.library.replace_song_tags(second, [SongTagAssignment(name=k, value=v, source="file") for k, v in tags.items()])

    def found(search: str) -> list[tuple[str, int]]:
        return [(row.song.normalized_path, row.total_songs) for row in db.library.list_reacquire(10, search=search)]

    stem = Path(first.normalized_path).stem
    assert found(stem.upper()) == [(first.normalized_path, 1)]
    # Words may be spread over the path and the tags; other tags are not searched.
    assert found("jonas") == [(second.normalized_path, 1)]
    assert found(f"perfect {Path(second.normalized_path).stem} BLUE") == [(second.normalized_path, 1)]
    assert found("house") == []
    assert found(f"{stem} no-such-word") == []
    assert found("%") == []  # typed characters are matched as they are
    assert found(Path(unflagged.normalized_path).stem) == []
    assert len(found("  ")) == 2


@pytest.mark.spec("20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file")
@pytest.mark.proves("A record the database already has is kept, because the file's note may be older.")
def test_a_first_record_is_stored_only_where_there_is_none(db, seed_data) -> None:
    first, second = seed_data["song_identities"][:2]
    db.library.set_conversion(second, source="flac 16-bit 44.1kHz", reacquire=None)

    assert db.library.set_conversion_if_unset(first, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k") is True
    assert db.library.set_conversion_if_unset(first, source="aac 96k 44.1kHz", reacquire="aac under 192k") is False
    assert db.library.set_conversion_if_unset(second, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k") is False

    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", "mp3 under 224k")
    assert db.library.get_conversion(second) == ("flac 16-bit 44.1kHz", None)


@pytest.mark.spec("20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once")
@pytest.mark.proves(
    "After one is changed, the list holds the songs that fall short of the new bars, without a scan, an analysis or a conversion."
)
def test_new_reasons_reach_every_song_of_a_source_and_only_those(db, seed_data) -> None:
    a, b, c = seed_data["song_identities"][:3]
    db.library.set_conversion(a, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.set_conversion(b, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.set_conversion(c, source="mp3 128k 44.1kHz; dismissed", reacquire=None)

    assert sorted(db.library.list_conversion_groups()) == [
        ("mp3 128k 44.1kHz", "mp3 under 224k"),
        ("mp3 128k 44.1kHz; dismissed", None),
    ]
    assert db.library.apply_reacquire_reasons({"mp3 128k 44.1kHz": None}) == 2
    assert db.library.apply_reacquire_reasons({"mp3 128k 44.1kHz": None}) == 0  # already so
    assert [db.library.get_conversion(s) for s in (a, b, c)] == [
        ("mp3 128k 44.1kHz", None),
        ("mp3 128k 44.1kHz", None),
        ("mp3 128k 44.1kHz; dismissed", None),
    ]
    assert db.library.apply_reacquire_reasons({"mp3 128k 44.1kHz": "mp3 under 320k"}) == 2
    assert db.library.get_conversion(a) == ("mp3 128k 44.1kHz", "mp3 under 320k")
    assert {row.song.normalized_path for row in db.library.list_reacquire(limit_albums=10)} == {
        a.normalized_path,
        b.normalized_path,
    }


@pytest.mark.spec("20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea")
@pytest.mark.proves("Scanning and analysing the same file again does not put it back on the list.")
def test_a_dismissed_song_stays_off_the_list_when_the_bars_are_applied_again(db, seed_data) -> None:
    first = seed_data["song_identities"][0]
    db.library.set_conversion(first, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.dismiss_reacquire(first)

    ((source, reason),) = db.library.list_conversion_groups()
    db.library.apply_reacquire_reasons({source: reason})

    assert db.library.list_reacquire(limit_albums=10) == []
    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz; dismissed", None)
