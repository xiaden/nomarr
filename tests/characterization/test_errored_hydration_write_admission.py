"""A song whose hydration errored neither holds back tag writing nor gets written.

One song whose hydration had errored kept ``not_hydrated``, so tag writing for a whole 46,000-song
library was refused (not_hydrated_count=1) until it was retried by hand.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from nomarr.components.library.library_song_state_comp import mark_song_unreadable, transition_song_state
from nomarr.components.library.reconciliation_comp import (
    claim_files_for_reconciliation,
    count_files_needing_reconciliation,
)
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_HYDRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_HYDRATED,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Generator

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]


@pytest.fixture
def library(db: Database, pg_engine) -> Generator[tuple[Library, SongIdentity, SongIdentity]]:
    """A library with one hydrated song and one not hydrated, both owed a write."""
    suffix = uuid.uuid4().hex[:10]
    created = db.library.create_library(Library(name=f"Errored-{suffix}", root_path=f"/tmp/errored-{suffix}"))
    with pg_engine.begin() as connection:
        library_id, library_uuid = connection.execute(
            text("SELECT id, library_uuid FROM libraries WHERE name = :name"), {"name": created.name}
        ).one()
        now = now_ms().value
        for name in ("hydrated.flac", "unhydrated.flac"):
            path = f"{created.root_path}/{name}"
            connection.execute(
                text(
                    "INSERT INTO songs (library_id, path, normalized_path, file_size, modified_time, created_at) "
                    "VALUES (:library_id, :path, :path, 1000, :now, :now)"
                ),
                {"library_id": library_id, "path": path, "now": now},
            )
        connection.execute(text("DELETE FROM pipeline_states WHERE library_id = :id"), {"id": library_id})
    library = Library(name=created.name, root_path=created.root_path, library_uuid=str(library_uuid))
    identity = LibraryIdentity(library_uuid=str(library_uuid), name=created.name, root_path=created.root_path)
    hydrated = SongIdentity(library=identity, normalized_path=f"{created.root_path}/hydrated.flac")
    unhydrated = SongIdentity(library=identity, normalized_path=f"{created.root_path}/unhydrated.flac")
    db.app.initialize_song_states([hydrated, unhydrated])
    transition_song_state(db, [hydrated], STATE_NOT_HYDRATED, STATE_HYDRATED)
    try:
        yield library, hydrated, unhydrated
    finally:
        db.library.remove_library(created)


@pytest.mark.spec("20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip")
@pytest.mark.proves("A song whose hydration errored is not waiting")
def test_an_errored_unhydrated_song_does_not_hold_back_tag_writing(db: Database, library) -> None:
    lib, _hydrated, unhydrated = library
    transition_song_state(db, [unhydrated], STATE_NOT_ERRORED, STATE_ERRORED)

    state = db.library.admit_tag_write(lib)

    assert state.tag_write_state == "writing"


@pytest.mark.spec("20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip")
@pytest.mark.proves("Tag writing waits while songs wait for hydration.")
def test_a_song_still_waiting_for_hydration_holds_back_tag_writing(db: Database, library) -> None:
    lib, _hydrated, _unhydrated = library

    with pytest.raises(LibraryOperationConflict) as refused:
        db.library.admit_tag_write(lib)

    assert refused.value.not_hydrated_count == 1


@pytest.mark.spec("20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip")
@pytest.mark.proves("It is skipped, not written, and written like any other once it is hydrated.")
def test_an_unhydrated_song_is_neither_claimed_nor_counted_for_writing(db: Database, library) -> None:
    lib, hydrated, unhydrated = library
    transition_song_state(db, [unhydrated], STATE_NOT_ERRORED, STATE_ERRORED)

    claimed = claim_files_for_reconciliation(db, lib, worker_id="test:errored")

    assert [c.identity for c in claimed] == [hydrated]
    assert count_files_needing_reconciliation(db, lib) == 1


@pytest.mark.spec("20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip")
@pytest.mark.proves("It is skipped, not written, and written like any other once it is hydrated.")
def test_a_song_whose_file_turns_out_unreadable_at_the_write_stops_waiting(db: Database, library) -> None:
    lib, hydrated, _unhydrated = library
    assert count_files_needing_reconciliation(db, lib) == 1

    mark_song_unreadable(db, hydrated)
    mark_song_unreadable(db, hydrated)  # a song that already errored is left as it is

    assert count_files_needing_reconciliation(db, lib) == 0
    transition_song_state(db, [hydrated], STATE_NOT_HYDRATED, STATE_HYDRATED)
    assert count_files_needing_reconciliation(db, lib) == 1
