from __future__ import annotations

from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_song_query_comp import locators_for_carriers
from nomarr.components.library.song_query_types import (
    HydratedSong,
    TrackSong,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song

LIBRARY = LibraryIdentity("library-uuid", name="music", root_path="/music")
LIBRARY_RECORD = Library(library_uuid="library-uuid", name="music", root_path="/music")


def song(path: str, *, title: str = "song") -> Song:
    return Song(
        path=f"/music/{path}",
        normalized_path=path,
        file_size=1,
        modified_time=1,
        duration_seconds=1.0,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1,
    )


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
@pytest.mark.unit
@pytest.mark.proves("A library is resolved by its UUID even when the name or path it was given is stale")
def test_resolves_against_uuid_bearing_library_not_path_prefix() -> None:
    other_record = Library(library_uuid="other-uuid", name="other", root_path="/other")
    other_identity = LibraryIdentity("other-uuid", name="other", root_path="/other")
    value = song("shared.flac")
    decoy = replace(value, path="/other/shared.flac")

    db = MagicMock()
    db.library.list_libraries.return_value = [LIBRARY_RECORD, other_record]

    def resolve(locators: list[SongIdentity]) -> list[Song]:
        return [value] if locators[0].library.library_uuid == "other-uuid" else [decoy]

    db.library.list_songs_by_identity.side_effect = resolve
    assert locators_for_carriers(db, [TrackSong(value, {}, None)]) == [SongIdentity(other_identity, "shared.flac")]


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.unit
@pytest.mark.proves("The same song always gets the same token, across restarts.")
def test_a_song_that_changed_state_since_it_was_read_still_gets_its_locator() -> None:
    """A worker may claim or finish tagging a song between two reads; its locator does not change."""
    read_earlier = song("busy.flac")
    read_now = replace(read_earlier, write_claimed_by="worker-1", tagged=False, scanned_at=99)
    db = MagicMock()
    db.library.list_libraries.return_value = [LIBRARY_RECORD]
    db.library.list_songs_by_identity.return_value = [read_now]

    assert locators_for_carriers(db, [HydratedSong(read_earlier, {})]) == [SongIdentity(LIBRARY, "busy.flac")]
