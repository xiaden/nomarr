"""Library song state helpers extracted from legacy persistence mixins."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.helpers.constants.db_batches import SONG_INSERT_BATCH
from nomarr.helpers.constants.file_states import (
    AXIS_PAIRS,
    STATE_CALIBRATED,
    STATE_ERRORED,
    STATE_HYDRATED,
    STATE_NOT_CALIBRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_HYDRATED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
    from nomarr.persistence.db import Database

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

logger = logging.getLogger(__name__)


# Build reverse lookup: given (from_vertex, to_vertex), verify the pair belongs to the same axis.
_VALID_TRANSITIONS: set[tuple[str, str]] = set()
for _positive, _negative in AXIS_PAIRS.values():
    _VALID_TRANSITIONS.add((_positive, _negative))
    _VALID_TRANSITIONS.add((_negative, _positive))

# The 8 negative poles are the second element of each axis pair. Deriving them
# from AXIS_PAIRS (rather than a ``not_`` name prefix) is required because one
# negative pole (``tags_not_fresh``) is not ``not_``-prefixed and would be
# missed by a prefix check (AR-SDR-6 stripped the legacy doc-collection
# prefix from these bare constants).
_NEGATIVE_STATE_VERTICES: frozenset[str] = frozenset(neg for _, neg in AXIS_PAIRS.values())


def transition_song_state(db: Database, songs: Sequence[SongIdentity], from_state: str, to_state: str) -> None:
    """Transition songs between boolean state vertices with axis-pair validation.

    Validates that ``from_state`` and ``to_state`` belong to the same axis pair
    as defined in ``AXIS_PAIRS`` before delegating to persistence.

    Raises:
        ValueError: If the from/to pair is not a valid axis transition.

    """
    if (from_state, to_state) not in _VALID_TRANSITIONS:
        msg = (
            f"Invalid state transition: {from_state!r} -> {to_state!r}. "
            f"Transitions must swap between poles of the same axis (see AXIS_PAIRS)."
        )
        raise ValueError(msg)
    if not songs:
        return

    unique_songs = list(dict.fromkeys(songs))
    # The facade owns locator resolution, assignment transaction, and axis-safe mutation.
    # One transaction per bounded chunk keeps a library-wide move inside the statement and row-lock limits.
    for start in range(0, len(unique_songs), SONG_INSERT_BATCH):
        db.app.transition_song_states(unique_songs[start : start + SONG_INSERT_BATCH], from_state, to_state)


def _library_identity(library: Library) -> LibraryIdentity | None:
    """Return the UUID-bearing identity for a persisted library.

    Unsaved/configuration-only ``Library`` values cannot scope a song read.  A
    missing UUID is therefore a semantic scoped miss, never an invitation to
    reconstruct an identity from a generated integer key or mutable name/path.
    """
    if library.library_uuid is None:
        return None
    return LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)


def _state_candidates(db: Database, state: str, library: Library | None = None) -> list[SongStateCandidate]:
    """Read semantic state candidates through the typed library facade."""
    library_identity = _library_identity(library) if library is not None else None
    if library is not None and library_identity is None:
        return []
    return db.library.list_songs_with_state(state, library=library_identity)


def _next_candidate(
    db: Database, state: str, library: Library | None, *, exclude_claimed: bool
) -> SongStateCandidate | None:
    """First song in *state* that is not errored (and, optionally, not claimed).

    One query, so a claim costs the same with 10 songs queued or 40,000. Loading
    every queued song to keep the first one made claims O(queue): ~590 ms each
    with 8k songs queued, measured 2026-11-16.
    """
    library_identity = _library_identity(library) if library is not None else None
    if library is not None and library_identity is None:
        return None
    return db.library.next_song_with_state(
        state, excluding_states=(STATE_ERRORED,), exclude_claimed=exclude_claimed, library=library_identity
    )


def _library_song_identities(db: Database, library: Library) -> list[SongIdentity]:
    """Derive locators from semantic library-scoped songs."""
    library_identity = _library_identity(library)
    if library_identity is None:
        return []
    return [
        SongIdentity(library=library_identity, normalized_path=song.normalized_path)
        for song in db.library.list_songs(library_identity, limit=None)
    ]


def initialize_song_states(db: Database, song: SongIdentity) -> None:
    """Initialize all canonical negative state poles for one located song."""
    db.app.initialize_song_states([song])


def discover_next_untagged_file(
    db: Database,
    library: Library | None = None,
    exclude_claimed: bool = True,
) -> SongStateCandidate | None:
    """Find the next semantic candidate eligible for ML discovery (one query)."""
    return _next_candidate(db, STATE_NOT_PROCESSED, library, exclude_claimed=exclude_claimed)


def count_untagged_files(db: Database, library: Library | None = None) -> int:
    """Count the songs still waiting for analysis: not processed and not errored (one query).

    Workers never claim an errored song, so counting one would keep its library in analysis forever.
    """
    library_identity = _library_identity(library) if library is not None else None
    if library is not None and library_identity is None:
        return 0
    return db.library.count_songs_with_state(
        STATE_NOT_PROCESSED, excluding_states=(STATE_ERRORED,), library=library_identity
    )


def discover_next_file_needing_tags(
    db: Database,
    library: Library | None = None,
    exclude_claimed: bool = True,
) -> SongStateCandidate | None:
    """Find the next semantic candidate needing audio tag extraction (one query)."""
    return _next_candidate(db, STATE_NOT_HYDRATED, library, exclude_claimed=exclude_claimed)


def get_errored_song_ids(db: Database, library: Library, limit: int | None = 500) -> list[SongIdentity]:
    """Return errored SongLocators for one library."""
    candidates = _state_candidates(db, STATE_ERRORED, library)
    identities = [candidate.identity for candidate in candidates]
    return identities if limit is None else identities[:limit]


def count_errored_songs(db: Database, library: Library) -> int:
    """Count errored songs for one library (one query; never loads the songs)."""
    library_identity = _library_identity(library)
    if library_identity is None:
        return 0
    return db.library.count_songs_with_state(STATE_ERRORED, library=library_identity)


def get_uncalibrated_tagged_song_paths(db: Database, library: Library) -> list[str]:
    """Paths of one library's tagged, not-calibrated songs, by normalized path (one query)."""
    library_identity = _library_identity(library)
    if library_identity is None:
        return []
    return db.library.list_song_paths_in_all_states([STATE_PROCESSED, STATE_NOT_CALIBRATED], library=library_identity)


def count_uncalibrated_tagged_songs(db: Database, library: Library) -> int:
    """How many tagged songs in one library are not calibrated (one COUNT; never loads the songs)."""
    library_identity = _library_identity(library)
    if library_identity is None:
        return 0
    return db.library.count_songs_in_all_states([STATE_PROCESSED, STATE_NOT_CALIBRATED], library=library_identity)


def get_calibration_status_by_library(db: Database) -> list[dict[str, Any]]:
    """Return per-library calibrated and not-calibrated counts."""
    counts = db.library.count_songs_in_states_by_library([STATE_CALIBRATED, STATE_NOT_CALIBRATED])
    return [
        {
            "library_id": library.name,
            "calibrated_count": counts.get((str(library.library_uuid), STATE_CALIBRATED), 0),
            "not_calibrated_count": counts.get((str(library.library_uuid), STATE_NOT_CALIBRATED), 0),
        }
        for library in db.library.list_libraries()
    ]


def library_has_tagged_files(db: Database, library: Library) -> bool:
    """Return whether a library contains at least one tagged song (one query, LIMIT 1)."""
    library_identity = _library_identity(library)
    if library_identity is None:
        return False
    return db.library.next_song_with_state(STATE_PROCESSED, library=library_identity) is not None


def count_songs_in_state(db: Database, state: str, library: Library | None = None) -> int:
    """How many songs are in *state*, in one library or all of them."""
    library_identity = _library_identity(library) if library is not None else None
    if library is not None and library_identity is None:
        return 0
    return db.library.count_songs_with_state(state, library=library_identity)


def bulk_set_not_calibrated(db: Database) -> int:
    """Transition all calibrated candidates back to not-calibrated."""
    candidates = _state_candidates(db, STATE_CALIBRATED)
    identities = [candidate.identity for candidate in candidates]
    if not identities:
        return 0
    transition_song_state(db, identities, STATE_CALIBRATED, STATE_NOT_CALIBRATED)
    return len(identities)


def bulk_set_not_hydrated(db: Database, library: Library | None = None) -> int:
    """Transition semantic library songs to ``not_hydrated`` for re-hydration."""
    if library is not None:
        identities = _library_song_identities(db, library)
    else:
        identities = [identity for lib in db.library.list_libraries() for identity in _library_song_identities(db, lib)]
    if not identities:
        return 0

    memberships: dict[SongIdentity, set[str]] = {}
    for start in range(0, len(identities), SONG_INSERT_BATCH):
        memberships.update(db.app.song_state_memberships(identities[start : start + SONG_INSERT_BATCH]))
    to_transition = [song for song in identities if STATE_HYDRATED in memberships.get(song, set())]
    to_add = [
        song
        for song in identities
        if STATE_HYDRATED not in memberships.get(song, set()) and STATE_NOT_HYDRATED not in memberships.get(song, set())
    ]
    to_recover = [song for song in identities if STATE_ERRORED in memberships.get(song, set())]

    if to_transition:
        transition_song_state(db, to_transition, STATE_HYDRATED, STATE_NOT_HYDRATED)
    for start in range(0, len(to_add), SONG_INSERT_BATCH):
        db.app.set_song_state(to_add[start : start + SONG_INSERT_BATCH], STATE_NOT_HYDRATED)
    if to_recover:
        transition_song_state(db, to_recover, STATE_ERRORED, STATE_NOT_ERRORED)

    return len({*to_transition, *to_add, *to_recover})
