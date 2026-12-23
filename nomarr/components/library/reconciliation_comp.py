"""Tag-reconciliation helpers extracted from legacy library-file persistence."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.helpers.constants.file_states import (
    STATE_NOT_HYDRATED,
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.persistence.db import Database


# Songs whose file tags need (re)writing.
_PENDING_STATES = (STATE_TAGS_NOT_FRESH, STATE_NOT_WRITTEN)
# A song is written only from hydrated tags; one whose hydration errored waits for Retry errored.
_NOT_WRITABLE_STATES = (STATE_NOT_HYDRATED,)


def claim_files_for_reconciliation(
    db: Database,
    library: Library,
    worker_id: str,
    batch_size: int = 100,
    lease_ms: int = 60000,
    *,
    exclude_locators: Collection[SongIdentity] = (),
) -> list[SongStateCandidate]:
    """Claim stale or pending songs as typed candidates addressed by semantic locators.

    ``exclude_locators`` is a read-only run-scoped exclusion filter. Excluded candidates
    are skipped **before** the ``batch_size`` cap, so a deep run of excluded candidates
    cannot consume every batch slot and starve the eligible queue tail.
    """
    if library.library_uuid is None:
        return []
    exclusion = set(exclude_locators)
    # Fetch one batch in SQL (plus room for run-local exclusions) instead of
    # materializing every pending song for each batch (#189).
    candidates = db.library.list_songs_in_any_state(
        _PENDING_STATES,
        library=LibraryIdentity(library.library_uuid, library.name, library.root_path),
        excluding_states=_NOT_WRITABLE_STATES,
        limit=batch_size + len(exclusion),
    )
    claimed: list[SongStateCandidate] = []
    now = now_ms().value
    for candidate in candidates:
        if candidate.identity in exclusion:
            continue
        if len(claimed) >= batch_size:
            break
        claim = WorkerClaim(
            identity=WorkerClaimIdentity(song=candidate.identity, worker_id=worker_id, claim_type="reconcile"),
            claimed_at_ms=now,
        )
        if db.app.add_claim(claim, lease_ms=lease_ms):
            claimed.append(candidate)
    return claimed


def set_file_written(
    db: Database, song: SongIdentity, worker_id: str, written: Sequence[SongTagAssignment] | None = None
) -> None:
    """Advance processing state after a successful tag write.

    *written* is the tag set the file was written from. When the song's tags no
    longer match it (a Curate edit landed during the write), the file holds the
    old tags: the song stays queued for another write and only the claim goes.
    An edit that lands after this check queues its own write.
    """
    if written is not None and _tag_set(db.library.list_tags_for_song(song)) != _tag_set(written):
        db.app.remove_claim(WorkerClaimIdentity(song=song, worker_id=worker_id, claim_type="reconcile"))
        return
    transition_song_state(db, [song], STATE_NOT_WRITTEN, STATE_WRITTEN)
    if STATE_TAGS_NOT_FRESH in db.app.song_state_membership(song):
        transition_song_state(db, [song], STATE_TAGS_NOT_FRESH, STATE_TAGS_CURRENT)
    db.app.remove_claim(WorkerClaimIdentity(song=song, worker_id=worker_id, claim_type="reconcile"))


def _tag_set(assignments: Sequence[SongTagAssignment]) -> set[tuple[str | None, str, str]]:
    return {(a.namespace, a.name, str(a.value)) for a in assignments}


def release_claim(db: Database, song: SongIdentity, worker_id: str) -> None:
    """Release a reconciliation claim addressed by its semantic locator."""
    db.app.remove_claim(WorkerClaimIdentity(song=song, worker_id=worker_id, claim_type="reconcile"))


def count_files_needing_reconciliation(
    db: Database,
    library: Library,
    *,
    exclude_locators: Collection[SongIdentity] = (),
) -> int:
    """Count locator-addressed songs whose database projection needs writing.

    Returns the identity-deduped union count minus ``exclude_locators``. The
    ``int`` return type and library-generic signature are unchanged; the keyword-only
    default ``()`` preserves current behaviour exactly.
    """
    if library.library_uuid is None:
        return 0
    library_identity = LibraryIdentity(library.library_uuid, library.name, library.root_path)
    total = db.library.count_songs_in_any_state(
        _PENDING_STATES, library=library_identity, excluding_states=_NOT_WRITABLE_STATES
    )
    if not exclude_locators:
        return total
    memberships = db.app.song_state_memberships(list(set(exclude_locators)))
    excluded_pending = sum(
        1 for states in memberships.values() if states & set(_PENDING_STATES) and not states & set(_NOT_WRITABLE_STATES)
    )
    return total - excluded_pending
