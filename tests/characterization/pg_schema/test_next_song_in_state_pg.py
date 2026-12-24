"""The next song to claim, in one query, is the song the old full scan picked.

Loading every queued song, every errored song and every claim to keep the first cost ~590 ms per
claim with 8k songs queued, and more as the queue grows. ``next_song_with_state`` does it in one
query. The oracle below is that slow algorithm, unchanged; they must agree on which song comes next
at every step, including byte-order library names (upper case before lower case), errored songs, and
untyped and typed claims.
"""

from __future__ import annotations

import pytest

from nomarr.components.library.library_song_state_comp import count_untagged_files
from nomarr.helpers.constants.file_states import STATE_ERRORED, STATE_NOT_PROCESSED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput
from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _old_next(db, library: LibraryIdentity | None):
    candidates = db.library.list_songs_with_state(STATE_NOT_PROCESSED, library=library)
    errored = {c.identity for c in db.library.list_songs_with_state(STATE_ERRORED, library=library)}
    claimed = {claim.song for claim in db.app.list_claims()}
    survivors = [c for c in candidates if c.identity not in errored and c.identity not in claimed]
    return survivors[0] if survivors else None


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
def test_claiming_one_song_at_a_time_follows_the_old_order(db, queue) -> None:
    _libraries, songs = queue
    db.app.set_song_state([songs[3], songs[9]], STATE_ERRORED)
    _claim(db, songs[5], claim_type="tag_write")  # a typed claim also blocks the song

    picked = []
    while True:
        expected = _old_next(db, None)
        actual = db.library.next_song_with_state(
            STATE_NOT_PROCESSED, excluding_states=(STATE_ERRORED,), exclude_claimed=True
        )
        assert actual == expected
        if actual is None:
            break
        picked.append(actual.identity)
        _claim(db, actual.identity)

    assert len(picked) == len(songs) - 3  # every song except the two errored and the typed claim
    assert picked[0].library.name == "Alpha"  # byte order: "Alpha" < "Zeta" < "alpha" < "beta"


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
