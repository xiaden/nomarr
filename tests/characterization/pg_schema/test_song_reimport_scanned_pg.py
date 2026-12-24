"""A song replaced by a re-import is scanned from the start.

A replacement row that starts as not_scanned stays so: every later scan skips the unchanged file, so nothing
would ever mark it.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.constants.file_states import STATE_NOT_HYDRATED, STATE_NOT_SCANNED, STATE_SCANNED
from nomarr.helpers.dataclasses.song_command_dataclass import SongReplacementInput, SongScanUpdate

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _with(db, state: str) -> set[str]:
    return {s.identity.normalized_path for s in db.library.list_songs_with_state(state)}


@pytest.mark.spec("20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import")
@pytest.mark.proves("so it is scanned from the start")
def test_replacement_row_is_scanned_and_still_owes_hydration(db, seed_data) -> None:
    old = seed_data["song_identities"][0]
    new = db.library.replace_song_for_reimport(
        old,
        SongReplacementInput(
            path=f"{old.library.root_path}/re-ripped.opus",
            scan=SongScanUpdate(
                normalized_path="re-ripped.opus", file_size=2048, modified_time=1797935212155, duration_seconds=181.0
            ),
        ),
    )
    # Spec: the replacement is scanned, not left at not_scanned for a scan that will never reach it.
    assert new.normalized_path in _with(db, STATE_SCANNED)
    assert new.normalized_path not in _with(db, STATE_NOT_SCANNED)
    # Spec: it owes hydration like any new song.
    assert new.normalized_path in _with(db, STATE_NOT_HYDRATED)
