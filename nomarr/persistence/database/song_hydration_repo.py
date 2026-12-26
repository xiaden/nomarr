"""SongHydrationRepository — atomic transactional song hydration.

Composes the hydration write set (tag replacement, relationship writes,
metadata-cache update, optional one-shot duration fill, and the state
transition) into a single atomic unit of work.  A failure in any statement
rolls back every preceding write, so a song can never be left half-hydrated.

This module is the repo-level home for the intent that ``LibrarySongsDb``'s
``hydrate_song`` / ``hydrate_songs_batch`` facades will expose.  It receives
the shared scoped session plus the collaborator repos (song / tag /
song-tag / song-state) so every statement runs on the same session inside the
surrounding unit of work — mirroring how the codebase composes repositories.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, tuple_

from nomarr.helpers.exceptions import EntityNotFoundError, LibraryOperationConflict
from nomarr.persistence.database.repo_helpers import atomic_unit_of_work
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.song_repo import SongRepository
    from nomarr.persistence.database.song_state_repo import SongStateRepository
    from nomarr.persistence.database.song_tag_repo import SongTagRepository
    from nomarr.persistence.database.tag_repo import TagRepository

# Entity / canonical-metadata tags (artist, album, genre, year, …) live in the
# ordinary default namespace, stored as the literal ``"default"``.
_DEFAULT_NAMESPACE = "default"
logger = logging.getLogger(__name__)


def _expand_tag_rows(entity_tags: Mapping[str, Sequence[Any]] | None) -> list[dict[str, Any]]:
    """Flatten the entity tag mapping into ``(name, value, namespace)`` rows.

    Each mapping value is a sequence of values for a tag name; one row is
    produced per ``(name, value)`` pair, all in the literal ``default``
    namespace. Nothing from a file's ``nom:`` namespace is imported.
    """
    return [
        {"name": str(name), "value": str(value), "namespace": _DEFAULT_NAMESPACE}
        for name, values in (entity_tags or {}).items()
        for value in values
    ]


def _unchanged_since_read(row: Mapping[str, Any], input: HydrateSongInput) -> bool:
    """False when the song's stored size or modified time is no longer the one its tags were read at."""
    return input.read_stat is None or input.read_stat == (row["file_size"], row["modified_time"])


class SongHydrationRepository:
    """Repository-level composer for the transactional song-hydration intent."""

    def __init__(
        self,
        *,
        session: scoped_session[Session],
        song_repo: SongRepository,
        tag_repo: TagRepository,
        song_tag_repo: SongTagRepository,
        song_state_repo: SongStateRepository,
        library_repo: LibraryRepository,
        pipeline_repo: Any | None = None,
    ) -> None:
        """Store the shared session and collaborator repos.

        All collaborator statements run on *session* inside the surrounding
        unit of work; no repo opens its own transaction.
        """
        self._session = session
        self._song_repo = song_repo
        self._tag_repo = tag_repo
        self._song_tag_repo = song_tag_repo
        self._song_state_repo = song_state_repo
        self._library_repo = library_repo
        self._pipeline_repo = pipeline_repo

    def assert_hydration_allowed(self, song: SongIdentity) -> None:
        """Reject hydration when the song's parent library is tag-writing.

        The lifecycle check resolves the locator's owning library and delegates
        to :class:`PipelineRepository`, which locks the parent library and
        pipeline rows. It is called from inside each hydration unit of work so
        the guard protects the accompanying mutation.
        """
        library = self._library_repo.get_library_by_uuid(song.library.library_uuid)
        if library is None:
            return
        if self._pipeline_repo is not None:
            self._pipeline_repo.assert_hydration_allowed(int(library["id"]))

    def refresh_hydrated_song(
        self, song: SongIdentity, input: HydrateSongInput, modified_time_ms: int, file_size: int
    ) -> None:
        """Refresh selected file-derived projections without changing lifecycle state.

        Tag edges, supplied metadata/duration values, and the observed modified
        time and size (a scan compares both) are updated atomically. Only a tag-write
        job calls this, so the guard is the physical-write one: it raises
        :class:`LibraryOperationConflict` while the library is scanning, never
        because of the write job that is calling.
        """
        with atomic_unit_of_work(self._session):
            if self._pipeline_repo is not None:
                library = self._library_repo.get_library_by_uuid(song.library.library_uuid)
                if library is not None:
                    self._pipeline_repo.assert_physical_write_allowed(int(library["id"]))
            resolved = self._resolve_song_id(song)
            song_id = int(resolved["id"])
            tag_rows = _expand_tag_rows(input.entity_tags)
            tag_ids = self._tag_repo.get_or_create_tags_batch(tag_rows) if tag_rows else {}
            edges = [
                {"song_id": song_id, "tag_id": tag_ids[(row["namespace"], str(row["name"]), str(row["value"]))]}
                for row in tag_rows
            ]
            self._song_tag_repo.replace_song_tags_batch(edges, song_ids=[song_id], keep_nomarr_owned=True)
            if input.metadata_cache:
                self._song_repo.update_song_metadata_fields(song_id, dict(input.metadata_cache))
            if input.duration_seconds is not None:
                self._song_repo.update_song_duration(song_id, input.duration_seconds)
            self._song_repo.update_song_stat_facts(song_id, modified_time_ms, file_size)

    def hydrate_song(self, song: SongIdentity, input: HydrateSongInput) -> None:
        """Hydrate one song inside a single atomic unit of work.

        Sequence (state transition LAST = commit point):
          1. Verify the song exists (raises :class:`EntityNotFoundError`); stop,
             writing nothing, when the input carries ``read_stat`` and the song's
             stored size or modified time is no longer that.
          2. Resolve/create all tags (entity) and replace the
             song's tag edges (full-replace, idempotent on retry; a file
             without tags clears them).
          3. Update the supplied metadata-cache fields (no-op on the current
             schema — the songs table has no cache columns, per ADR-045).
          4. Fill ``duration_seconds`` only if the input supplies one AND the
             row does not already have one (one-shot).
          5. Transition ``not_hydrated`` → ``hydrated`` (preserves other axes).

         A failure in any statement rolls back all preceding writes. Hydration
         is guarded against active tag writing inside the same unit of work, so
         the lifecycle predicate and the state transition cannot be separated by
         a concurrent tag-write admission.

         Args:
            song: Locator-addressed identity of the song to hydrate.
            input: The hydration payload (entity tags,
                   metadata-cache fields, optional duration).

        """
        with atomic_unit_of_work(self._session):
            if self._pipeline_repo is not None:
                self.assert_hydration_allowed(song)
            resolved = self._resolve_song_id(song)
            if not _unchanged_since_read(resolved, input):
                return
            song_id = int(resolved["id"])

            # Full replace, also when the file now carries no tags: the edges it had are removed
            # (owner-written ``nom`` tags stay), exactly as ``hydrate_songs_batch`` does.
            tag_rows = _expand_tag_rows(input.entity_tags)
            tag_ids = self._tag_repo.get_or_create_tags_batch(tag_rows) if tag_rows else {}
            edges = [
                {
                    "song_id": song_id,
                    "tag_id": tag_ids[(r["namespace"], r["name"], r["value"])],
                }
                for r in tag_rows
            ]
            self._song_tag_repo.replace_song_tags_batch(edges, song_ids=[song_id], keep_nomarr_owned=True)

            if input.metadata_cache:
                self._song_repo.update_song_metadata_fields(song_id, dict(input.metadata_cache))

            if input.duration_seconds is not None:
                self._song_repo.set_duration_if_unset(song_id, input.duration_seconds)

            if input.conversion_source is not None:
                self._song_repo.set_conversions_if_unset({song_id: (input.conversion_source, input.reacquire_reason)})

            # State transition is the LAST write (commit point).
            self._song_state_repo.transition_to_hydrated([song_id])

    def _resolve_song_ids_bulk(self, songs: Sequence[SongIdentity]) -> list[Mapping[str, Any]]:
        """Resolve a chunk of locators with one bounded joined query."""
        if not songs:
            return []
        keys = list(dict.fromkeys((song.library.library_uuid, song.normalized_path) for song in songs))
        with map_persistence_exceptions(self._session):
            rows = (
                self._session.execute(
                    select(Song.__table__, Library.__table__.c.library_uuid)
                    .join(Library.__table__, Library.__table__.c.id == Song.__table__.c.library_id)
                    .where(tuple_(Library.__table__.c.library_uuid, Song.__table__.c.normalized_path).in_(keys))
                )
                .mappings()
                .all()
            )
        by_key = {(row["library_uuid"], row["normalized_path"]): row for row in rows}
        resolved: list[Mapping[str, Any]] = []
        for song in songs:
            row = by_key.get((song.library.library_uuid, song.normalized_path))
            if row is None:
                raise EntityNotFoundError("Song not found during hydration")
            resolved.append(dict(row))
        return resolved

    def _resolve_song_id(self, song: SongIdentity) -> Mapping[str, Any]:
        """Resolve a public locator to its private storage row, or raise.

        The generated ``songs.id`` is produced and consumed only inside
        persistence: it never leaves this repository as application identity.
        Raises :class:`EntityNotFoundError` when the library UUID or the
        ``(library, normalized_path)`` locator has no matching row.
        """
        library = self._library_repo.get_library_by_uuid(song.library.library_uuid)
        row = (
            self._song_repo.get_song_by_normalized_path(int(library["id"]), song.normalized_path)
            if library is not None
            else None
        )
        if row is None:
            raise EntityNotFoundError("Song not found during hydration")
        return row

    def hydrate_songs_batch(
        self,
        inputs: Sequence[tuple[SongIdentity, HydrateSongInput]],
        *,
        chunk_size: int = 100,
    ) -> int:
        """Hydrate many songs in bounded, atomically-committed chunks.

        Splits *inputs* into chunks of *chunk_size*.  Each chunk runs its tag
        lookup/inserts, relationship replacement, cache updates, duration fill,
        and state transitions with set-based statements (no per-song/per-tag
        loop), and commits atomically via one unit of work.  Returns the number
        of inputs successfully committed.

        Chunk-unit semantics (per the hydration contract): each chunk is one atomic unit
        of work.  A missing song or a database error inside a chunk fails that
        chunk's unit, rolls back ALL of its writes, and is logged; remaining
        chunks still run and are counted normally.
        Duplicate song ids / tag values within a chunk and repeated identical
        inputs across calls are harmless (dedup + conflict-safe inserts +
        full-replace edges make the operation idempotent).

        Args:
            inputs: Locator-addressed hydration intents as
                ``(song_identity, payload)`` pairs.
            chunk_size: Maximum number of inputs per atomic chunk.

        Returns:
            Number of inputs whose chunk committed successfully.

        """
        if not inputs:
            return 0
        committed = 0
        for start in range(0, len(inputs), chunk_size):
            chunk = inputs[start : start + chunk_size]
            try:
                self._hydrate_chunk(chunk)
            except LibraryOperationConflict:
                # Lifecycle conflicts are authoritative safety outcomes, not a
                # failed chunk. Never count or conceal them as ordinary errors.
                raise
            except Exception:
                # Chunk unit already rolled back; keep going, but do not hide
                # the failed chunk from operators.
                logger.exception(
                    "Song hydration chunk failed",
                    extra={"hydration_count": len(chunk)},
                )
                continue
            committed += len(chunk)
        return committed

    def _hydrate_chunk(self, inputs: Sequence[tuple[SongIdentity, HydrateSongInput]]) -> None:
        """Run one chunk of hydrations as a single atomic unit of work."""
        with atomic_unit_of_work(self._session):
            # Guard every owning library inside the same transaction as the
            # chunk mutation. Conflicts remain typed safety outcomes.
            if self._pipeline_repo is not None:
                for library_uuid in dict.fromkeys(song.library.library_uuid for song, _ in inputs):
                    library = self._library_repo.get_library_by_uuid(library_uuid)
                    if library is not None:
                        self._pipeline_repo.assert_hydration_allowed(int(library["id"]))
            resolved = self._resolve_song_ids_bulk([song for song, _ in inputs])
            # A song whose file changed after its tags were read stays not_hydrated and is read again.
            current = [
                pair for pair in zip(resolved, inputs, strict=True) if _unchanged_since_read(pair[0], pair[1][1])
            ]
            if not current:
                return
            resolved = [row for row, _ in current]
            inputs = [pair for _, pair in current]
            song_ids = [row["id"] for row in resolved]
            # Build all tag rows + edges across the whole chunk (set-based).
            all_tag_rows: list[dict[str, Any]] = []
            tag_rows_by_song: dict[int, list[dict[str, Any]]] = {}
            for song_id, (_, input) in zip(song_ids, inputs, strict=True):
                rows = _expand_tag_rows(input.entity_tags)
                # A song repeated in the chunk ends with its last input's tags, as sequential
                # hydrate_song calls would leave it; the tags of every input are still created.
                tag_rows_by_song[song_id] = rows
                all_tag_rows.extend(rows)

            edges: list[dict[str, Any]] = []
            if all_tag_rows:
                unique_tag_rows = list(
                    {(row["namespace"], row["name"], row["value"]): row for row in all_tag_rows}.values()
                )
                tag_ids = self._tag_repo.get_or_create_tags_batch(unique_tag_rows)
                for song_id, rows in tag_rows_by_song.items():
                    edges.extend(
                        {
                            "song_id": song_id,
                            "tag_id": tag_ids[(r["namespace"], r["name"], r["value"])],
                        }
                        for r in rows
                    )
            self._song_tag_repo.replace_song_tags_batch(edges, song_ids=song_ids, keep_nomarr_owned=True)

            # Metadata-cache updates (no-op on current schema per ADR-045).
            cache_by_song: dict[int, dict[str, Any]] = {
                song_id: dict(input.metadata_cache)
                for song_id, (_, input) in zip(song_ids, inputs, strict=True)
                if input.metadata_cache
            }
            self._song_repo.update_song_metadata_fields_batch(cache_by_song)

            # One-shot duration fill across the chunk (single statement).
            # A song repeated in the chunk keeps the first duration, as sequential hydrate_song calls do.
            durations: dict[int, float] = {}
            for song_id, (_, input) in zip(song_ids, inputs, strict=True):
                if input.duration_seconds is not None:
                    durations.setdefault(song_id, input.duration_seconds)
            self._song_repo.set_durations_if_unset(durations)

            # A file's conversion note becomes the song's source record only where the database has none.
            self._song_repo.set_conversions_if_unset(
                {
                    song_id: (input.conversion_source, input.reacquire_reason)
                    for song_id, (_, input) in zip(song_ids, inputs, strict=True)
                    if input.conversion_source is not None
                }
            )

            # State transition is the LAST write (commit point).
            self._song_state_repo.transition_to_hydrated(song_ids)
