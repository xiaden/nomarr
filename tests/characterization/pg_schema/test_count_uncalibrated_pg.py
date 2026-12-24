"""The pipeline status counts songs awaiting calibration with one COUNT.

The status behind the events stream asks for this count all the time, so it has to be cheap.
"""

from __future__ import annotations

import pytest

from nomarr.components.library.library_song_state_comp import (
    count_uncalibrated_tagged_songs,
    get_uncalibrated_tagged_song_paths,
)
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_PROCESSED, STATE_PROCESSED

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261223-054503-the-pipeline-status-counts-songs-awaiting-calibration-with-one-count")
@pytest.mark.proves("The count equals the number of songs holding both states.")
def test_count_equals_the_songs_holding_both_states(db, seed_data) -> None:
    first, second, third = seed_data["song_identities"][:3]
    db.app.set_song_state([first, second], STATE_PROCESSED)
    db.app.set_song_state([third], STATE_NOT_PROCESSED)
    db.app.set_song_state([second], STATE_CALIBRATED)

    for library in db.library.list_libraries():
        # Spec: the count is the songs that are processed and not calibrated, as the old list gave.
        assert count_uncalibrated_tagged_songs(db, library) == len(get_uncalibrated_tagged_song_paths(db, library))
    # Spec: in the first library only the first song is processed and still not calibrated.
    lib = next(lib for lib in db.library.list_libraries() if lib.library_uuid == first.library.library_uuid)
    assert count_uncalibrated_tagged_songs(db, lib) == 1
