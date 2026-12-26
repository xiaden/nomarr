"""The next song to claim, in one query, is the oldest queued song nobody holds.

Loading every queued song, every errored song and every claim to keep the first cost ~590 ms per
claim with 8k songs queued, and sorting the queue by path still cost 350-420 ms at 46k. The claim is
the lowest song id (the scan order) in one query that stops at the first match, so it costs the same
with 10 or 200,000 songs queued. Errored songs and untyped and typed claims are skipped.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

from nomarr.components.library.library_song_state_comp import count_untagged_files
from nomarr.helpers.constants.file_states import STATE_ERRORED, STATE_NOT_PROCESSED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput
from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity
from nomarr.persistence.database.song_state_repo import next_song_in_state_statement

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.fixture
def queue(db):
    for lib in db.library.list_libraries():
        db.library.remove_library(lib)
    libraries = [
        db.library.create_library(Library(name=name, root_path=f"/music/{index}"))
        for index, name in enumerate(["beta", "Alpha", "alpha", "Zeta"])
    ]
    songs = []
    for lib in libraries:
        identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
        songs += db.library.add_songs_to_library_batch(
            [
                SongUpsertInput(
                    library=identity,
                    path=f"{lib.root_path}/{name}",
                    scan=SongScanUpdate(normalized_path=name, file_size=1, modified_time=1, duration_seconds=1.0),
                )
                for name in ("b.flac", "B.flac", "a/z.mp3", "a.mp3")
            ]
        )
    yield libraries, songs
    for lib in db.library.list_libraries():
        db.library.remove_library(lib)


def _identity(lib: Library) -> LibraryIdentity:
    return LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)


def _claim(db, song, claim_type: str | None = None) -> None:
    assert db.app.add_claim(
        WorkerClaim(
            identity=WorkerClaimIdentity(song=song, worker_id="worker:tag:0", claim_type=claim_type),
            claimed_at_ms=1,
        )
    )


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("orders results the same way every time")
def test_claiming_one_song_at_a_time_follows_the_scan_order(db, queue) -> None:
    _libraries, songs = queue
    db.app.set_song_state([songs[3], songs[9]], STATE_ERRORED)
    _claim(db, songs[5], claim_type="tag_write")  # a typed claim also blocks the song
    expected = [song for index, song in enumerate(songs) if index not in (3, 5, 9)]

    picked = []
    while True:
        actual = db.library.next_song_with_state(
            STATE_NOT_PROCESSED, excluding_states=(STATE_ERRORED,), exclude_claimed=True
        )
        if actual is None:
            break
        picked.append(actual.identity)
        _claim(db, actual.identity)

    assert picked == expected  # every song except the two errored and the typed claim, oldest first


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("orders results the same way every time")
def test_a_claim_reads_the_same_few_rows_however_many_songs_are_queued(db, queue, pg_engine) -> None:
    """The statement walks the (state, song) index and stops at the first match: no sort, no scan of the queue."""
    queued = 20_000
    with pg_engine.begin() as conn:
        library_id = conn.execute(text("SELECT id FROM libraries LIMIT 1")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO songs (library_id, path, normalized_path, file_size, modified_time, created_at) "
                "SELECT :lib, '/bulk/' || g, 'bulk/' || g, 1, 1, 1 FROM generate_series(1, :n) g"
            ),
            {"lib": library_id, "n": queued},
        )
        conn.execute(
            text(
                "INSERT INTO song_state_assignments (song_id, state_id, created_at) "
                "SELECT s.id, st.id, 1 FROM songs s, song_states st "
                "WHERE st.name = 'not_processed' AND s.normalized_path LIKE 'bulk/%'"
            )
        )
        conn.execute(text("ANALYZE song_state_assignments"))
        statement = next_song_in_state_statement(
            STATE_NOT_PROCESSED, excluding_states=(STATE_ERRORED,), exclude_claimed=True
        ).compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
        plan = conn.execute(text(f"EXPLAIN (ANALYZE, FORMAT JSON) {statement}")).scalar_one()

    def rows_read(node: dict) -> int:
        return node.get("Actual Rows", 0) * node.get("Actual Loops", 1) + sum(
            rows_read(child) for child in node.get("Plans", [])
        )

    assert "Sort" not in json.dumps(plan[0]["Plan"])
    assert rows_read(plan[0]["Plan"]) < 100  # 20,000 songs queued


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("The song stays in the library and is marked errored until its file changes or someone retries it.")
def test_an_errored_song_is_not_counted_as_waiting_for_analysis(db, queue) -> None:
    """Workers never claim an errored song. One that still counted as waiting kept its library in
    analysis forever, so calibration and tag writing never started."""
    libraries, songs = queue
    library = libraries[0]
    own = [song for song in songs if song.library == _identity(library)]
    assert count_untagged_files(db, library) == len(own)

    db.app.set_song_state(own[:1], STATE_ERRORED)
    assert count_untagged_files(db, library) == len(own) - 1

    db.app.set_song_state(own[1:], STATE_ERRORED)
    assert count_untagged_files(db, library) == 0
    assert db.library.count_songs_with_state(STATE_NOT_PROCESSED, library=_identity(library)) == len(own)
