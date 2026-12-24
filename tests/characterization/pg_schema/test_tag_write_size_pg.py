"""A tag write stores the rewritten file's modified time and size together.

Writing tags can change a file's size, so the stored size has to follow the write.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together")
@pytest.mark.proves("written in one transaction (the size is never written with a stale time)")
def test_size_is_stored_with_a_newer_or_equal_time_never_with_a_stale_one(db, seed_data) -> None:
    song = seed_data["song_identities"][0]
    before = db.library.get_song(song)
    assert before is not None

    # Spec: a newer time and the new size are stored together.
    assert db.library.set_modified_time(song, before.modified_time + 1000, file_size=777).status == "UPDATED"
    after = db.library.get_song(song)
    assert (after.modified_time, after.file_size) == (before.modified_time + 1000, 777)

    # Spec: the same time with a new size (a write within the same millisecond) still stores the size.
    assert db.library.set_modified_time(song, after.modified_time, file_size=778).status == "UNCHANGED"
    assert db.library.get_song(song).file_size == 778

    # Spec: a stale time writes neither.
    assert db.library.set_modified_time(song, 1, file_size=5).status == "STALE_VALUE"
    assert db.library.get_song(song).file_size == 778
