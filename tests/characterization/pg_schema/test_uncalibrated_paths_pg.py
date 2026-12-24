"""Calibration apply finds the paths of the songs awaiting calibration in one statement.

Calibration apply gets the paths with the songs instead of reading each song again for its path.
"""

from __future__ import annotations

import pytest
from sqlalchemy import event

from nomarr.components.library.library_song_state_comp import get_uncalibrated_tagged_song_paths
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED, STATE_PROCESSED

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261223-084721-calibration-apply-finds-the-paths-of-the-songs-awaiting-calibration-in-o")
@pytest.mark.proves(
    "Starting a calibration apply reads the paths of each enabled library's tagged, not-calibrated songs with one query ordered by normalized path."
)
def test_paths_come_from_one_statement_and_match_the_songs(db, seed_data) -> None:
    first, second, third = seed_data["song_identities"][:3]
    db.app.set_song_state([first, second, third], STATE_PROCESSED)
    db.app.set_song_state([first, second], STATE_NOT_CALIBRATED)
    db.app.set_song_state([third], STATE_CALIBRATED)
    lib = next(lib for lib in db.library.list_libraries() if lib.library_uuid == first.library.library_uuid)
    expected = [db.library.get_song(i).path for i in sorted((first, second), key=lambda i: i.normalized_path)]

    statements: list[str] = []
    engine = db._scoped.get_bind()

    def watch(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", watch)
    try:
        paths = get_uncalibrated_tagged_song_paths(db, lib)
    finally:
        event.remove(engine, "before_cursor_execute", watch)

    # Spec: the paths of the songs in both states, ordered by normalized path.
    assert paths == expected
    assert len(paths) == 2
    # Spec: one SELECT of songs, plus at most the one lookup of the library; never one read per song.
    assert sum("FROM songs" in s for s in statements) == 1
    assert len(statements) <= 2
