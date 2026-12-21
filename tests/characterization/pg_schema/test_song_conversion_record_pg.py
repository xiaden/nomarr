"""The conversion record lives on the song row, and the 1.0 migration moves the old tags onto it.

Spec: what a file was before conversion and why to re-acquire it are two song columns
(``conversion_source``, ``reacquire_reason``), never tags; revision ``song_conversion_20261220``
moves existing ``nom:source`` / ``nom:reacquire`` tags into them, deletes the tags, and queues
written songs for one more write so the tags leave the files too.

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
