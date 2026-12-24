"""Library-wide song state moves run in bounded batches."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_song_state_comp import (
    bulk_set_not_calibrated,
    bulk_set_not_hydrated,
)
from nomarr.components.library.scan_lifecycle_comp import update_scan_progress
from nomarr.helpers.constants.db_batches import SONG_INSERT_BATCH
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_LIBRARY = Library(name="Main", root_path="/music", library_uuid="11111111-1111-1111-1111-111111111111")
_IDENTITY = LibraryIdentity(_LIBRARY.library_uuid, _LIBRARY.name, _LIBRARY.root_path)  # type: ignore[arg-type]


def _songs(count: int) -> list[SongIdentity]:
    return [SongIdentity(library=_IDENTITY, normalized_path=f"{n}.mp3") for n in range(count)]


@pytest.mark.spec("20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r")
@pytest.mark.proves("Every database operation is split into batches small enough")
@pytest.mark.unit
def test_not_calibrated_reset_moves_songs_in_bounded_batches() -> None:
    db = MagicMock()
    songs = _songs(2 * SONG_INSERT_BATCH + 7)
    db.library.list_songs_with_state.return_value = [MagicMock(identity=song) for song in songs]

    assert bulk_set_not_calibrated(db) == len(songs)

    sizes = [len(call.args[0]) for call in db.app.transition_song_states.call_args_list]
    assert sizes == [SONG_INSERT_BATCH, SONG_INSERT_BATCH, 7]


@pytest.mark.spec("20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r")
@pytest.mark.proves("Every database operation is split into batches small enough")
@pytest.mark.unit
def test_rehydration_reset_reads_and_writes_states_in_bounded_batches() -> None:
    db = MagicMock()
    songs = _songs(SONG_INSERT_BATCH + 3)
    db.library.list_songs.return_value = [MagicMock(normalized_path=song.normalized_path) for song in songs]
    db.app.song_state_memberships.side_effect = lambda batch: {song: {"hydrated"} for song in batch}

    assert bulk_set_not_hydrated(db, _LIBRARY) == len(songs)

    assert [len(c.args[0]) for c in db.app.song_state_memberships.call_args_list] == [SONG_INSERT_BATCH, 3]
    assert [len(c.args[0]) for c in db.app.transition_song_states.call_args_list] == [SONG_INSERT_BATCH, 3]


@pytest.mark.spec("20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca")
@pytest.mark.proves("A dead, stalled or interrupted scan releases its library for the next scan")
@pytest.mark.unit
def test_a_scan_error_closes_the_scan_record() -> None:
    """A crashed scan that only reports its error would stay in_progress and block the next scan."""
    db = MagicMock()

    update_scan_progress(db, _LIBRARY, scan_error="boom")

    assert db.library.record_scan_progress.call_args.kwargs["status"] == "error"
    update_scan_progress(db, _LIBRARY, progress=3)
    assert db.library.record_scan_progress.call_args.kwargs["status"] is None
