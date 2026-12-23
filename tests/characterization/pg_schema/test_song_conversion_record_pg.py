"""The conversion record lives on the song row.

Spec: what a file was before conversion and why to re-acquire it are two song columns
(``conversion_source``, ``reacquire_reason``), never tags; the baseline creates them.

"""

from __future__ import annotations

from pathlib import Path

import pytest

ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.spec("20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted")
def test_record_is_stored_listed_and_cleared_on_the_song(db, seed_data) -> None:
    # Spec: set, read, list by reason and clear the record without touching the song's tags.
    first, second = seed_data["song_identities"][:2]
    db.library.set_conversion(first, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.set_conversion(second, source="flac 16-bit 44.1kHz", reacquire=None)

    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", "mp3 under 224k")
    # Spec: the songs with a record are listed in one read, so a restarted conversion can leave
    # out what an earlier run already did.
    assert db.library.list_assessed_paths(first.library) == {first.normalized_path, second.normalized_path}
    listed = db.library.list_reacquire(limit_per_reason=10)
    assert [(s.normalized_path, reason, source, total) for s, reason, source, total, _, _ in listed] == [
        (first.normalized_path, "mp3 under 224k", "mp3 128k 44.1kHz", 1)
    ]
    # Spec: the listing carries the song's file path and its title/artist/album, so the
    # re-acquire page needs no per-song lookups.
    song = db.library.get_song(first)
    assert song is not None
    shown = {t.name: t.value for t in db.library.list_tags_for_song(first) if t.namespace == "default"}
    assert listed[0][4] == song.path
    assert listed[0][5] == {k: str(shown.get(k, "")) for k in ("title", "artist", "album")}
    assert not [t for t in db.library.list_tags_for_song(first) if "source" in t.name or "reacquire" in t.name]

    assert db.library.clear_reacquire(first) is True
    assert db.library.clear_reacquire(first) is False
    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", None)


@pytest.mark.spec("20261223-050026-every-song-flagged-for-re-acquiring-can-be-reached-by-paging-its-reason-")
def test_reacquire_list_pages_by_offset_and_reason(db, seed_data) -> None:
    """Spec: a reason of any size is walked page by page to its last song, and one reason can be asked for.

    """
    *songs, other = seed_data["song_identities"][:3]
    for song in songs:
        db.library.set_conversion(song, source="mp3 128k", reacquire="lowpass")
    db.library.set_conversion(other, source="mp3 96k", reacquire="mp3 under 224k")

    by_path = sorted(s.normalized_path for s in songs)
    pages = [
        [row[0].normalized_path for row in db.library.list_reacquire(1, offset=offset, reason="lowpass")]
        for offset in (0, 1, 2)
    ]
    assert pages == [by_path[:1], by_path[1:], []]
    # Spec: each row still carries the reason's full count, so the list knows how far there is to go.
    assert {row[3] for row in db.library.list_reacquire(1, offset=1, reason="lowpass")} == {2}
    # Spec: without a reason, every reason gets its own page.
    assert {row[1] for row in db.library.list_reacquire(1)} == {"lowpass", "mp3 under 224k"}
