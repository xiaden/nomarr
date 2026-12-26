"""Song and folder sub-facade for the library persistence surface.

Locator-addressed persistence facade: song operations are addressed by the
semantic ``SongIdentity`` locator (``LibraryIdentity.library_uuid`` plus the
library-relative normalized path, ADR-048). The private ``songs.id``,
``libraries.id``, and owning-library foreign keys are resolved internally only
to reach the row and never cross this facade; a locator that no longer resolves
is a deterministic miss (``None``/empty/``MISSING_LOCATOR``), never an integer
fallback.

The scalar write surface is exactly the three locator intents
``set_modified_time(SongIdentity, int)``, ``set_last_tagged(SongIdentity, int)``,
and ``set_chromaprint(SongIdentity, ChromaprintValue)``; each validates before
SQL, delegates to one short repository-owned transaction, and returns a
``FieldWriteResult`` carrying the seven-status business vocabulary (``UPDATED``,
``UNCHANGED``, ``STALE_VALUE``, ``INVALID_VALUE``, ``MISSING_LOCATOR``,
``INFRA_FAILURE``, ``AMBIGUOUS_COMMIT``). Operational failures propagate as
mapped domain exceptions rather than statuses, and no row, storage id, SQLSTATE,
or session detail is exposed. Legacy integer scalar writers/forwarders are
deleted, not wrapped.

Wired into ``LibraryDb`` as its ``songs`` namespace. Library-scoped methods accept
the domain ``Library`` natural key and resolve the storage ``library_id``
internally, and folder-facing methods use the ``LibraryFolder`` value object with
relative-path identity.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.helpers.constants.move_detection import CHROMAPRINT_MATCH_LIMIT
from nomarr.helpers.dataclasses.song_command_dataclass import (
    ChromaprintValue,
    FieldWriteResult,
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongRemoval,
    SongReplacementInput,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_dataclass import ChromaprintSongMatches
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.dto.format_conversion_dto import FlaggedSong
from nomarr.helpers.like_pattern_helper import escape_like
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.mappers.song_mapper import song_row_to_domain
from nomarr.persistence.sql.song_id_pin import pinned_id, pinned_library_id, remember, remember_library

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput
    from nomarr.persistence.database.app_repo import AppRepository
    from nomarr.persistence.database.folder_repo import FolderRepository
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.song_hydration_repo import SongHydrationRepository
    from nomarr.persistence.database.song_repo import SongRepository
    from nomarr.persistence.database.song_state_repo import SongStateRepository


class LibrarySongsDb:
    """Persistence sub-facade for library song and folder operations.

    Domain identity for library-scoped calls is the UUID-bearing
    ``LibraryIdentity`` / ``SongIdentity`` / ``SongLocator`` contract; the storage
    ``library_id`` is resolved internally.
    Repository rows are mapped to :class:`Song` / :class:`LibraryFolder` before
    crossing this boundary; callers never need to know the storage row shape.
    """

    def __init__(
        self,
        *,
        session: scoped_session[Session],
        song_repo: SongRepository,
        folder_repo: FolderRepository,
        song_state_repo: SongStateRepository,
        song_hydration_repo: SongHydrationRepository,
        library_repo: LibraryRepository,
        app_repo: AppRepository | None = None,
    ) -> None:
        self._session = session
        self._song_repo = song_repo
        self._folder_repo = folder_repo
        self._song_state_repo = song_state_repo
        self._song_hydration_repo = song_hydration_repo
        self._library_repo = library_repo
        self._app_repo = app_repo

    def _resolve_library_id(self, library: Library) -> int:
        """Resolve a domain ``Library``'s immutable UUID to its storage row id.

        The id is used only to reach the row; it never crosses this facade. A
        domain ``Library`` with no ``library_uuid`` (for example an unsaved
        configuration input) cannot address persistent songs and is treated as
        missing.
        """
        if library.library_uuid is None:
            raise LookupError(f"Library {library.name!r} has no library_uuid")
        row = self._library_repo.get_library_by_uuid(library.library_uuid)
        if row is None:
            raise LookupError(f"Library {library.library_uuid!r} does not exist")
        return int(row["id"])

    def _resolve_library_identity(self, identity: LibraryIdentity) -> int:
        """Resolve a UUID ``LibraryIdentity`` to its private storage row id.

        Dedicated resolver for the typed single-song command; keeps the
        ``Library``-typed ``_resolve_library_id`` used by unrelated methods
        alongside it. The id is used only to reach the row and never crosses this
        facade. An unknown ``library_uuid`` is a missing library (``LookupError``),
        never a fabricated lookup.
        """
        row = self._library_repo.get_library_by_uuid(identity.library_uuid)
        if row is None:
            raise LookupError(f"Library {identity.library_uuid!r} does not exist")
        return int(row["id"])

    def _try_resolve_library_identity(self, identity: LibraryIdentity) -> int | None:
        """Resolve a UUID ``LibraryIdentity`` to its private storage row id.

        Unlike ``_resolve_library_identity`` this returns ``None`` (never raises)
        when the library cannot be resolved. It backs locator reads where an
        unresolvable owning library is a deterministic miss, not an error. The id
        never crosses this facade.
        """
        pinned = pinned_library_id(identity.library_uuid)
        if pinned is not None:
            return pinned
        row = self._library_repo.get_library_by_uuid(identity.library_uuid)
        if row is None:
            return None
        return remember_library(identity.library_uuid, int(row["id"]))

    def _resolve_song_id(self, identity: SongIdentity) -> int | None:
        """Resolve a semantic song locator to a private storage id."""
        pinned = pinned_id(identity)
        if pinned is not None:
            return pinned
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return None
        row = self._song_repo.get_song_by_normalized_path(library_id, identity.normalized_path)
        return remember(identity, int(row["id"]) if row is not None else None)

    # ── internal folder payload translation ──────────────────────────────

    def _folder_payload(self, library_id: int, folder: LibraryFolder) -> dict[str, Any]:
        """Translate a domain ``LibraryFolder`` into a storage folder payload.

        ``parent_path`` is resolved to the storage ``parent_id`` here; the id
        never leaves this facade. ``path`` is the library-relative path.
        """
        parent_id: int | None = None
        if folder.parent_path is not None:
            parent_id = self._folder_repo.get_folder_id_by_path(library_id, folder.parent_path)
        return {
            "path": folder.path,
            "name": folder.name,
            "parent_id": parent_id,
            "mtime": folder.mtime,
            "file_count": folder.file_count,
            "last_scanned_at": folder.last_scanned_at,
        }

    # ------------------------------------------------------------------
    # Song lookups
    # ------------------------------------------------------------------

    def get_song(self, identity: SongIdentity) -> Song | None:
        """Get a song addressed by its natural locator ``SongIdentity``.

        ``identity`` is the mutable, request-scoped SongLocator (ADR-048); the
        owning library's storage id and the generated ``songs.id`` are resolved
        privately and never cross this facade. A locator whose library or song
        no longer resolves is a deterministic ``None`` miss, never an error and
        never an integer fallback.
        """
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return None
        row = self._song_repo.get_song_by_normalized_path(library_id, identity.normalized_path)
        return song_row_to_domain(row) if row is not None else None

    def get_conversion(self, identity: SongIdentity) -> tuple[str | None, str | None] | None:
        """``(source, reacquire_reason)`` recorded for a song; ``None`` when it no longer resolves."""
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return None
        return self._song_repo.get_conversion(library_id, identity.normalized_path)

    def set_conversion(self, identity: SongIdentity, *, source: str | None, reacquire: str | None) -> bool:
        """Record what a song's file was before conversion and why to re-acquire it (``None`` clears)."""
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return False
        return self._song_repo.set_conversion(library_id, identity.normalized_path, source=source, reacquire=reacquire)

    def set_conversion_if_unset(self, identity: SongIdentity, *, source: str, reacquire: str | None) -> bool:
        """Record a first assessment; ``False`` when the song already has a source record or no longer resolves."""
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return False
        return self._song_repo.set_conversion_if_unset(
            library_id, identity.normalized_path, source=source, reacquire=reacquire
        )

    def dismiss_reacquire(self, identity: SongIdentity) -> list[SongIdentity]:
        """Mark a flagged song dismissed; the song if it changed, none when it had no flag or no longer resolves."""
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return []
        paths = self._song_repo.dismiss_reacquire(library_id, identity.normalized_path)
        return [SongIdentity(library=identity.library, normalized_path=path) for path in paths]

    def dismiss_reacquire_album(self, identity: SongIdentity) -> list[SongIdentity]:
        """Mark every flagged song in the folder of *identity* dismissed; the songs changed."""
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return []
        paths = self._song_repo.dismiss_reacquire_album(library_id, identity.normalized_path)
        return [SongIdentity(library=identity.library, normalized_path=path) for path in paths]

    def list_conversion_groups(self) -> list[tuple[str, str | None]]:
        """Every distinct ``(source record, re-acquire reason)`` pair held by songs."""
        return self._song_repo.list_conversion_groups()

    def list_left_out_groups(self) -> list[tuple[str, int]]:
        """Every distinct source record marked "no better copy" (not dismissed) with the songs holding it."""
        return self._song_repo.list_left_out_groups()

    def apply_reacquire_reasons(self, reasons: Mapping[str, str | None]) -> int:
        """Set the reason of every song whose source record is a key of *reasons*; returns the songs changed."""
        return self._song_repo.apply_reacquire_reasons(reasons)

    def list_reacquire(
        self, limit_albums: int, *, offset: int = 0, reason: str | None = None, search: str = ""
    ) -> list[FlaggedSong]:
        """Per reason, the flagged songs of the *limit_albums* albums after the first *offset* (by folder).

        Only *reason* when given, and only songs holding every word of *search* in their
        path, title, artist or album.
        """
        libraries = {
            int(row["id"]): LibraryIdentity(library_uuid=row["library_uuid"], name=row["name"], root_path=row["path"])
            for row in self._library_repo.list_libraries()
        }
        rows = self._song_repo.list_reacquire(limit_albums, offset=offset, reason=reason, search=search)
        return [
            FlaggedSong(
                song=SongIdentity(library=library, normalized_path=row.pop("normalized_path")),
                **row,
            )
            for row in rows
            if (library := libraries.get(row.pop("library_id"))) is not None
        ]

    def get_song_by_path(self, path: str, library: Library) -> Song | None:
        """Get a library song by path within its owning library."""
        library_id = self._resolve_library_id(library)
        row = self._song_repo.get_song_by_path(path, library_id)
        return song_row_to_domain(row) if row is not None else None

    def get_song_by_normalized_path(
        self,
        library: LibraryIdentity,
        normalized_path: str,
    ) -> Song | None:
        """Get a song by its canonical normalized path within a library.

        ``library`` is the natural ``LibraryIdentity`` locator; a library or
        song that does not resolve is a deterministic ``None`` miss.
        """
        library_id = self._try_resolve_library_identity(library)
        if library_id is None:
            return None
        row = self._song_repo.get_song_by_normalized_path(library_id, normalized_path)
        return song_row_to_domain(row) if row is not None else None

    def find_song_by_path_any_library(self, path: str) -> Song | None:
        """Find a song by path when the caller intentionally searches all libraries."""
        row = self._song_repo.get_song_by_path_unscoped(path)
        return song_row_to_domain(row) if row is not None else None

    def list_songs_by_identity(self, identities: Sequence[SongIdentity]) -> list[Song]:
        """Return domain songs for the given natural locators (ADR-048).

        Order-preserving: each returned song corresponds to its input locator in
        the same position. Locators whose owning library or song cannot be
        resolved are omitted deterministically; empty input yields ``[]``. No
        generated ``songs.id`` or library row id is accepted or returned.
        """
        if not identities:
            return []
        # Resolve each distinct owning library UUID to its private id.
        distinct_uuids = list(dict.fromkeys(ident.library.library_uuid for ident in identities))
        if not distinct_uuids:
            return []
        library_ids = self._library_repo.get_library_ids_by_uuids(distinct_uuids)
        # Collect (library_id, normalized_path) targets for resolvable libraries.
        targets: list[tuple[int, str]] = []
        target_ids: list[tuple[int, str]] = []
        for ident in identities:
            lib_id = library_ids.get(ident.library.library_uuid)
            if lib_id is None:
                continue
            targets.append((lib_id, ident.normalized_path))
            target_ids.append((lib_id, ident.normalized_path))
        if not targets:
            return []
        # Resolve the target normalized paths to private song ids and fetch rows
        # once; then map back through the input order.
        song_id_by_loc = self._song_repo.get_song_ids_by_normalized_paths(targets)
        found_ids = list(set(song_id_by_loc.values()))
        rows_by_id: dict[int, Any] = {}
        if found_ids:
            rows_by_id = {int(r["id"]): r for r in self._song_repo.get_songs_by_ids(found_ids)}
        result: list[Song] = []
        for lib_id, normalized_path in target_ids:
            song_row_id = song_id_by_loc.get((lib_id, normalized_path))
            row = rows_by_id.get(song_row_id) if song_row_id is not None else None
            if row is None:
                continue
            result.append(song_row_to_domain(row))
        return result

    def count_recently_tagged(self, cutoff_ms: int) -> int:
        """Count songs tagged since the given cutoff timestamp (epoch ms)."""
        return self._song_repo.count_recently_tagged(cutoff_ms)

    def list_songs(
        self,
        library: LibraryIdentity,
        *,
        limit: int | None = None,
        with_chromaprint: bool = True,
    ) -> list[Song]:
        """Return domain songs belonging to a library, with optional limit.

        ``with_chromaprint=False`` leaves each song's ``chromaprint`` ``None``
        without reading it, for whole-library jobs that never use it.

        ``library`` is the required natural ``LibraryIdentity`` locator (there
        is no cross-library listing primitive. An unresolvable
        library is a deterministic ``LookupError`` (typed error), never a row or
        integer fallback.
        """
        library_id = self._resolve_library_identity(library)
        rows = self._song_repo.list_songs(library_id, limit=limit, with_chromaprint=with_chromaprint)
        return [song_row_to_domain(row) for row in rows]

    def list_assessed_sources(self, library: LibraryIdentity) -> dict[str, str]:
        """``normalized_path -> recorded source`` of a library's songs that already have a conversion record."""
        return self._song_repo.list_assessed_sources(self._resolve_library_identity(library))

    def list_song_sizes(self, library: LibraryIdentity) -> list[tuple[str, int, float | None]]:
        """``(normalized_path, file_size, duration_seconds)`` for every song in a library, unordered."""
        return self._song_repo.list_song_sizes(self._resolve_library_identity(library))

    def count_songs(self, library: Library) -> int:
        """Count songs in a library."""
        library_id = self._resolve_library_id(library)
        return self._song_repo.count_songs(library_id)

    def song_totals(self, library: Library | None = None) -> tuple[int, float, int]:
        """``(songs, total duration seconds, total bytes)`` for one library, or all with ``None``."""
        return self._song_repo.song_totals(None if library is None else self._resolve_library_id(library))

    def count_songs_for_library(self, library: Library) -> int:
        """Return the number of songs belonging to a library."""
        library_id = self._resolve_library_id(library)
        return self._song_repo.count_songs(library_id)

    def count_library_folders(self, library: Library) -> int:
        """Return the number of a library's folders holding audio files, as of the last scan."""
        return self._folder_repo.count_folders_with_files(self._resolve_library_id(library))

    def _candidates_for_song_ids(self, song_ids: list[int]) -> list[SongStateCandidate]:
        """Typed candidates (locator, song, states) for song ids, in input order."""
        unique_ids = list(dict.fromkeys(song_ids))
        rows = self._song_repo.get_songs_by_ids(unique_ids)
        rows_by_id: dict[int, Any] = {int(r["id"]): r for r in rows}
        if not rows_by_id:
            return []
        memberships = self._song_state_repo.get_song_states_for_songs(list(rows_by_id))
        library_ids = {int(r["library_id"]) for r in rows_by_id.values()}
        library_rows = (
            {int(r["id"]): r for r in self._library_repo.get_libraries_by_ids(list(library_ids))} if library_ids else {}
        )

        candidates: list[SongStateCandidate] = []
        seen: set[tuple[int, str]] = set()
        for song_id in unique_ids:
            row = rows_by_id.get(song_id)
            if row is None:
                continue
            library_id = int(row["library_id"])
            normalized_path = row["normalized_path"]
            if (library_id, normalized_path) in seen:
                continue
            seen.add((library_id, normalized_path))
            library_row = library_rows.get(library_id)
            if library_row is None:
                # Cannot form a natural locator without the owning library's key.
                continue
            identity = SongIdentity(
                library=LibraryIdentity(
                    library_uuid=library_row["library_uuid"],
                    name=library_row["name"],
                    root_path=library_row["path"],
                ),
                normalized_path=normalized_path,
            )
            song = song_row_to_domain(row)
            states = tuple(sorted(memberships.get(int(row["id"]), set())))
            candidates.append(SongStateCandidate(identity=identity, song=song, states=states))

        return candidates

    def list_songs_in_any_state(
        self,
        states: Sequence[str],
        *,
        library: LibraryIdentity,
        excluding_states: Sequence[str] = (),
        limit: int | None = None,
    ) -> list[SongStateCandidate]:
        """The library's songs in any of *states* and none of *excluding_states*, by path; limit in SQL."""
        library_id = self._try_resolve_library_identity(library)
        if library_id is None:
            return []
        song_ids = self._song_state_repo.list_library_song_ids_in_states(
            library_id, states, excluding_states=excluding_states, limit=limit
        )
        return self._candidates_for_song_ids(song_ids)

    def count_songs_in_any_state(
        self, states: Sequence[str], *, library: LibraryIdentity, excluding_states: Sequence[str] = ()
    ) -> int:
        """Count the library's distinct songs in any of *states* and none of *excluding_states* (in SQL)."""
        library_id = self._try_resolve_library_identity(library)
        if library_id is None:
            return 0
        return self._song_state_repo.count_library_songs_in_states(
            library_id, states, excluding_states=excluding_states
        )

    def list_song_paths_in_all_states(self, states: Sequence[str], *, library: LibraryIdentity) -> list[str]:
        """Paths of the library's songs that are in every one of *states*, by normalized path (in SQL)."""
        library_id = self._try_resolve_library_identity(library)
        if library_id is None:
            return []
        return self._song_state_repo.list_library_song_paths_in_all_states(library_id, states)

    def search_song_page(
        self,
        *,
        text: str = "",
        artist: str | None = None,
        album: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[SongStateCandidate], int]:
        """One sorted page of songs matching text/artist/album substrings, plus the total."""
        song_ids, total = self._song_repo.search_song_page(
            text_pattern=f"%{escape_like(text)}%" if text else None,
            artist_pattern=f"%{escape_like(artist)}%" if artist else None,
            album_pattern=f"%{escape_like(album)}%" if album else None,
            limit=limit,
            offset=offset,
        )
        return self._candidates_for_song_ids(song_ids), total

    def list_songs_with_state(
        self,
        state: str,
        *,
        library: LibraryIdentity | None = None,
        order_by_activity: bool = False,
        limit: int | None = None,
    ) -> list[SongStateCandidate]:
        """Return typed candidates for songs currently in *state*.

        Each result carries the semantic ``SongStateCandidate`` (``SongIdentity``
        locator + domain ``Song`` + sorted state-name membership) only. Storage
        rows, assignment/edge rows, ``songs.id``, and ``library_id`` never cross
        this boundary; private joins/ids are resolved internally from
        ``song_state_repo`` / ``song_repo`` / ``library_repo`` primitives.

        Deterministic behavior:
          * no song in *state* (or an unknown/blank state) -> ``[]``;
          * duplicate state rows and duplicate song rows are de-duplicated by
            persistence identity, preserving the first state-repository order;
          * *library* given and unresolvable -> ``[]`` (a scoped miss);
          * *library* ``None`` -> candidates across all libraries, ordered by
            ``(library name, root_path, normalized_path)``;
          * ``order_by_activity=True`` -> newest scan/tag activity first,
            tie-broken by library name/root and normalized path;
          * ``limit`` applied after ordering.

        A missing owning library row is an unresolvable/stale locator and is
        omitted, while malformed row-to-domain or locator data raises its
        typed mapper/value error; raw rows are never returned as a fallback.
        The read does not hydrate songs or mutate state. No caller
        transaction/session is opened or managed.
        """
        if not isinstance(state, str) or not state.strip():
            return []
        library_id: int | None = None
        if library is not None:
            library_id = self._try_resolve_library_identity(library)
            if library_id is None:
                return []
        if order_by_activity and limit is not None:
            # Only the newest *limit* songs: order and cut in the database.
            song_ids = self._song_state_repo.list_song_ids_in_state_by_activity(
                state, limit=limit, library_id=library_id
            )
        elif library_id is not None:
            song_ids = self._song_state_repo.list_library_song_ids_in_states(library_id, [state])
        else:
            song_ids = self._song_state_repo.list_songs_in_state(state)
        candidates = self._candidates_for_song_ids(song_ids)

        if order_by_activity:

            def _activity(candidate: SongStateCandidate) -> int:
                return max(candidate.song.scanned_at or 0, candidate.song.last_tagged_at or 0)

            candidates.sort(
                key=lambda c: (
                    -_activity(c),
                    c.identity.library.name or "",
                    c.identity.normalized_path,
                )
            )
        else:
            candidates.sort(
                key=lambda c: (
                    c.identity.library.name or "",
                    c.identity.library.root_path or "",
                    c.identity.normalized_path,
                )
            )
        if limit is not None:
            return candidates[:limit]
        return candidates

    def next_song_with_state(
        self,
        state: str,
        *,
        excluding_states: Sequence[str] = (),
        exclude_claimed: bool = False,
        library: LibraryIdentity | None = None,
    ) -> SongStateCandidate | None:
        """The oldest-scanned song in *state* (lowest song id), in one query.

        Songs also in any of *excluding_states*, and (with ``exclude_claimed``)
        songs any worker has claimed, are skipped. The id order, not the path
        order of ``list_songs_with_state``, keeps the cost of a claim independent
        of the queue length. ``None`` when nothing qualifies or *library* does
        not resolve.
        """
        if not isinstance(state, str) or not state.strip():
            return None
        library_id: int | None = None
        if library is not None:
            library_id = self._try_resolve_library_identity(library)
            if library_id is None:
                return None
        song_id = self._song_state_repo.next_song_id_in_state(
            state, excluding_states=excluding_states, exclude_claimed=exclude_claimed, library_id=library_id
        )
        if song_id is None:
            return None
        candidates = self._candidates_for_song_ids([song_id])
        return candidates[0] if candidates else None

    def count_songs_with_state(
        self, state: str, *, excluding_states: Sequence[str] = (), library: LibraryIdentity | None = None
    ) -> int:
        """Count the distinct songs in *state* and in none of *excluding_states*, in one query."""
        if not isinstance(state, str) or not state.strip():
            return 0
        library_id: int | None = None
        if library is not None:
            library_id = self._try_resolve_library_identity(library)
            if library_id is None:
                return 0
        return self._song_state_repo.count_distinct_songs_in_state(
            state, excluding_states=excluding_states, library_id=library_id
        )

    def list_songs_with_state_among(
        self,
        state: str,
        *,
        library: LibraryIdentity,
        songs: Sequence[Song],
    ) -> list[SongStateCandidate]:
        """Return typed candidates for the supplied songs that are in *state*.

        Bounded variant of :meth:`list_songs_with_state`: instead of materializing
        every song in *state* across the library, it resolves the supplied song
        locators (``library`` + each ``song.normalized_path``) to private ids and
        keeps only the ones whose membership includes *state*. This bounds the
        per-folder walk working set by the folder's song set rather than total
        library size.

        Deterministic behavior:
          * unknown/blank *state* -> ``[]``;
          * empty *songs* -> ``[]`` with no repository calls;
          * unresolvable *library* -> ``[]`` (a scoped miss);
          * songs that resolve to no row, or that are not in *state*, are
            omitted (the caller represents them as ``has_tagged_state=False``);
          * results are ordered by ``(library name, root_path, normalized_path)``.

        Private ``songs.id``/``libraries.id`` are resolved internally and never
        cross this boundary. No hydration, state mutation, or caller
        transaction/session management.
        """
        if not isinstance(state, str) or not state.strip():
            return []
        if not songs:
            return []
        library_id = self._try_resolve_library_identity(library)
        if library_id is None:
            return []
        targets = [(library_id, song.normalized_path) for song in songs]
        song_id_by_loc = self._song_repo.get_song_ids_by_normalized_paths(targets)
        unique_ids = list(dict.fromkeys(song_id_by_loc.values()))
        if not unique_ids:
            return []
        memberships = self._song_state_repo.get_song_states_for_songs(unique_ids)
        filtered_ids = [sid for sid in unique_ids if state in memberships.get(sid, set())]
        if not filtered_ids:
            return []
        rows = self._song_repo.get_songs_by_ids(filtered_ids)
        rows_by_id: dict[int, Any] = {int(r["id"]): r for r in rows}
        if not rows_by_id:
            return []
        library_ids = {int(r["library_id"]) for r in rows_by_id.values()}
        library_rows = (
            {int(r["id"]): r for r in self._library_repo.get_libraries_by_ids(list(library_ids))} if library_ids else {}
        )

        candidates: list[SongStateCandidate] = []
        seen: set[tuple[int, str]] = set()
        for row in rows_by_id.values():
            row_library_id = int(row["library_id"])
            normalized_path = row["normalized_path"]
            if (row_library_id, normalized_path) in seen:
                continue
            seen.add((row_library_id, normalized_path))
            library_row = library_rows.get(row_library_id)
            if library_row is None:
                # Cannot form a natural locator without the owning library's key.
                continue
            identity = SongIdentity(
                library=LibraryIdentity(
                    library_uuid=library_row["library_uuid"],
                    name=library_row["name"],
                    root_path=library_row["path"],
                ),
                normalized_path=normalized_path,
            )
            song = song_row_to_domain(row)
            states = tuple(sorted(memberships.get(int(row["id"]), set())))
            candidates.append(SongStateCandidate(identity=identity, song=song, states=states))

        candidates.sort(
            key=lambda c: (
                c.identity.library.name or "",
                c.identity.library.root_path or "",
                c.identity.normalized_path,
            )
        )
        return candidates

    def find_library_song_by_chromaprint(
        self,
        library: Library,
        chromaprint: str,
    ) -> Song | None:
        """Find a library song by its Chromaprint fingerprint."""
        library_id = self._resolve_library_id(library)
        row = self._song_repo.find_song_by_chromaprint(library_id, chromaprint)
        return song_row_to_domain(row) if row is not None else None

    def list_library_songs_by_chromaprint(
        self,
        library: Library,
        chromaprint: str,
        *,
        limit: int = CHROMAPRINT_MATCH_LIMIT,
    ) -> ChromaprintSongMatches:
        """Return bounded semantic matches and whether the population is complete.

        The owning library's storage id remains private. A false ``complete``
        value means the nominal window was truncated and must not drive move
        relocation decisions.
        """
        library_id = self._resolve_library_id(library)
        result = self._song_repo.list_songs_by_chromaprint(library_id, chromaprint, limit=limit)
        return ChromaprintSongMatches(
            songs=tuple(song_row_to_domain(row) for row in result["songs"]),
            complete=result["complete"],
        )

    # ------------------------------------------------------------------
    # Song mutations
    # ------------------------------------------------------------------

    def _song_upsert_payload(self, command: SongUpsertInput) -> dict[str, Any]:
        """Map a sealed single-song command to a private repository row payload.

        Maps only the approved persistence fields. State flags and the unused
        ``folder_id`` assignment are intentionally omitted so update behavior is
        unchanged. ``chromaprint`` is a persistence-owned ``None`` default
        (matching the value the prior single-song payload stored), and
        ``scanned_at`` defaults to the current time unless ``command.scan``
        supplies one.

        A scan-less command is rejected: the ``songs`` row contract requires the
        scan-sourced ``file_size``/``modified_time`` columns, which are non-null
        with no persistence default and no other source, so a command without
        ``scan`` cannot produce an insertable row. The sole production caller
        always supplies scan metadata; scan-less commands were never a supported
        legacy path, so no prior error behavior is displaced.

        Raises:
            ValueError: If ``command.scan`` is ``None``.

        """
        scan = command.scan
        if scan is None:
            raise ValueError(
                "add_song_to_library() requires scan metadata: file_size/"
                "modified_time are non-null songs columns with no persistence "
                "default and no other source"
            )
        payload: dict[str, Any] = {
            "path": command.path,
            "normalized_path": scan.normalized_path,
            "file_size": scan.file_size,
            "modified_time": scan.modified_time,
            "duration_seconds": scan.duration_seconds,
            "chromaprint": None,
            "last_tagged_at": command.last_tagged_at,
            "scanned_at": now_ms().value,
        }
        if scan.scanned_at is not None:
            payload["scanned_at"] = scan.scanned_at
        return payload

    def add_song_to_library(self, command: SongUpsertInput) -> SongIdentity:
        """Insert or update one library-song row and initialize only new rows.

        Single-command form of :meth:`add_songs_to_library_batch`; the upsert and the
        create-only state initialization run in one facade-owned transaction.

        Args:
            command: The typed song upsert intent; its scan metadata must be set.

        Returns:
            The resolved ``SongIdentity`` for the upserted song.

        Raises:
            ValueError: If ``command.scan`` is ``None``.
        """
        return self.add_songs_to_library_batch([command])[0]

    def add_songs_to_library_batch(self, commands: Sequence[SongUpsertInput]) -> list[SongIdentity]:
        """Upsert typed songs and initialize state only for new rows, atomically.

        The song-row upsert and the create-only state initialization share ONE
        facade-owned transaction: both repositories are called with ``commit=False``
        and the facade issues a single ``self._session.commit()``. Any failure rolls the
        whole transaction back and re-raises, so a row is never left committed without
        its state initialization.

        New song ids are resolved by path via ``get_song_ids_by_paths`` rather than from
        ``INSERT ... RETURNING`` order, which PostgreSQL does not guarantee.

        A batch may span libraries: the commands are grouped by library and every group
        is written in the same transaction, so the whole batch commits or none of it does.

        Args:
            commands: Typed upsert intents; an empty sequence returns ``[]``.

        Returns:
            One ``SongIdentity`` per input command, in input order.

        Raises:
            ValueError: If any command's scan metadata is ``None``.
        """
        commands = list(commands)
        if not commands:
            return []
        libraries = dict.fromkeys(command.library for command in commands)
        library_ids = {library: self._resolve_library_identity(library) for library in libraries}
        payloads = [self._song_upsert_payload(command) for command in commands]
        groups: dict[LibraryIdentity, list[dict[str, Any]]] = {library: [] for library in library_ids}
        for command, payload in zip(commands, payloads, strict=True):
            groups[command.library].append(payload)
        try:
            for library, group in groups.items():
                self._upsert_library_group(library_ids[library], group)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return [
            SongIdentity(library=command.library, normalized_path=payload["normalized_path"])
            for command, payload in zip(commands, payloads, strict=True)
        ]

    def _upsert_library_group(self, library_id: int, payloads: list[dict[str, Any]]) -> None:
        """Upsert one library's songs and initialize state for the new rows, uncommitted."""
        paths = [payload["path"] for payload in payloads]
        existing = set(self._song_repo.list_existing_song_paths(library_id, paths))
        song_ids = self._song_repo.upsert_songs_for_library(library_id, payloads, commit=False)
        if len(song_ids) != len(payloads):
            raise RuntimeError("song batch upsert returned an unexpected row count")
        # Do not use the INSERT ... RETURNING row order to associate ids with
        # payloads. PostgreSQL does not guarantee that order matches VALUES.
        new_paths = [path for path in paths if path not in existing]
        if new_paths:
            song_ids_by_path = self._song_repo.get_song_ids_by_paths(library_id, new_paths)
            self._song_state_repo.initialize_song_states([song_ids_by_path[path] for path in new_paths], commit=False)

    def replace_song_for_reimport(self, song: SongIdentity, replacement: SongReplacementInput) -> SongIdentity:
        """Atomically replace a locator-addressed song with a fresh scan snapshot.

        The existing row is removed and the replacement row is inserted in one
        facade-owned transaction. The new row receives initialized song-state
        assignments (including fresh ``not_hydrated`` and ``not_written`` debt)
        and is ``scanned``, since it is built from the scan snapshot: a later
        scan skips the unchanged file and would never mark it, while reconciliation claims for the old row are cleaned up.
        The season mark a person decided or made moves to the new row. The
        replacement is addressed by ``SongIdentity`` and returns its new
        normalized-path locator; storage row ids remain private.

        Args:
            song: Existing semantic locator to replace.
            replacement: Filesystem path and scan metadata for the newly observed
                file.

        Returns:
            The semantic locator of the inserted replacement row.

        Raises:
            LookupError: If ``song`` does not resolve.
            ValueError: If the replacement scan has no normalized path.
            RuntimeError: If the replacement row count or claim-cleanup repository
                is invalid.
        """
        library_id = self._resolve_library_identity(song.library)
        old = self._song_repo.get_song_by_normalized_path(library_id, song.normalized_path)
        if old is None:
            raise LookupError("song locator does not resolve")
        payload = {
            "path": replacement.path,
            "normalized_path": replacement.scan.normalized_path,
            "file_size": replacement.scan.file_size,
            "modified_time": replacement.scan.modified_time,
            "duration_seconds": replacement.scan.duration_seconds,
            "chromaprint": None,
            "scanned_at": replacement.scan.scanned_at or now_ms().value,
        }
        if payload["normalized_path"] is None:
            raise ValueError("replacement normalized_path must not be null")
        try:
            old_song_id = int(old["id"])
            payload |= self._song_repo.kept_season_mark(old_song_id)
            self._song_repo.delete_song_uncommitted(old_song_id)
            ids = self._song_repo.upsert_songs_for_library(library_id, [payload], commit=False)
            if len(ids) != 1:
                raise RuntimeError("replacement insert returned an unexpected row count")
            new_id = self._song_repo.get_song_ids_by_paths(library_id, [replacement.path])[replacement.path]
            self._song_state_repo.initialize_song_states([new_id], commit=False)
            self._song_state_repo.transition_state_for_songs([new_id], "not_scanned", "scanned", commit=False)
            if self._app_repo is None:
                raise RuntimeError("replacement claim cleanup repository is unavailable")
            self._app_repo._remove_reconcile_claim_for_song_id(
                old_song_id, f"reconcile:{song.library.name or song.library.library_uuid}", commit=False
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return SongIdentity(song.library, str(payload["normalized_path"]))

    def move_library_song(self, command: SongPathUpdate) -> SongIdentity | None:
        """Atomically relocate one existing Song from its source locator.

        One persistence intent for a complete Song move addressed by the **source
        locator** ``command.song_identity`` (``SongIdentity(library,
        normalized_path)``; ADR-048). Persistence alone resolves ``(library,
        source_normalized_path)`` to the private library row id and song row, then
        applies the destination physical ``new_path`` and the complete scan
        snapshot (destination normalized path, file size, mtime, duration,
        validity, scan timestamp) to the existing song row *in place* in one
        repository transaction: path, normalized path, and scan metadata commit
        together or not at all, so the natural locators and scan metadata can never
        diverge after a partial failure. The source-locator predicates participate
        in the same statement/transaction; no separate lookup race.

        ``song_identity`` is a mutable, request-scoped locator, not a stable
        identity. This never inserts, deletes, or recreates a row, and Song
        associations (tags, state assignments, streams, embeddings) remain
        attached. No generated row id, library id, repository, session, or raw row
        crosses this facade.

        Returns the destination ``SongIdentity`` (``command.song_identity.library``
        with the destination normalized path) when the move commits, or ``None``
        when the source locator is stale/missing (its library or song no longer
        resolves). ``None`` is a safe no-op miss — no replacement row is fabricated
        and no other row is relocated (ADR-048 §5). This supersedes the historical ``LookupError`` taxonomy for move addressing;
        stale or missing source locators are represented by the current ``None``
        no-op contract rather than raised lookup errors.

        Raises:
            ValueError: If ``command.scan.normalized_path`` is ``None``. The
                ``songs.normalized_path`` column is NOT NULL (with a
                ``(library_id, normalized_path)`` unique constraint), so an
                unrepresentable destination (the defensive out-of-root move case)
                is rejected atomically *before* any write rather than stored as
                ``None`` or silently dropped from the atomic update.
            DuplicateEntityError: If the destination collides on
                ``(library_id, path)`` or ``(library_id, normalized_path)`` (the
                row keeps its owning library on a move), mapped from persistence;
                the whole move rolls back leaving the original row unchanged.

        """
        source = command.song_identity
        scan = command.scan
        if scan.normalized_path is None:
            raise ValueError(
                "move_library_song() requires a normalized_path: songs."
                "normalized_path is NOT NULL and cannot store None"
            )
        # Resolve the source library's private id privately. A source locator whose
        # owning library cannot be resolved is a stale/missing source -> None miss
        # (ADR-048), never a fabricated integer fallback.
        library_row = self._library_repo.get_library_by_uuid(source.library.library_uuid)
        if library_row is None:
            return None
        library_id = int(library_row["id"])
        payload: dict[str, Any] = {
            "path": command.new_path,
            "normalized_path": scan.normalized_path,
            "file_size": scan.file_size,
            "modified_time": scan.modified_time,
            "duration_seconds": scan.duration_seconds,
            "scanned_at": scan.scanned_at if scan.scanned_at is not None else now_ms().value,
        }
        # One statement/transaction matching the source locator, never an integer
        # id lookup. Source predicates live in the same UPDATE.
        if not self._song_repo.move_song(library_id, source.normalized_path, payload):
            return None
        return SongIdentity(library=source.library, normalized_path=scan.normalized_path)

    def set_modified_time(
        self, song: SongIdentity, modified_time_ms: int, *, file_size: int | None = None
    ) -> FieldWriteResult:
        """Set a song's stored modified-time addressed by its locator.

        *file_size*, when given, is stored with the time (same transaction, not
        with a stale time), so a rewritten file still matches its row on the next scan.

        Pre-SQL validation: a non-``SongIdentity`` song, a non-``int``/``bool``
        value, or a negative timestamp returns ``FieldWriteResult("INVALID_VALUE")``
        without touching the session. A locator whose owning library does not
        resolve, or whose song does not resolve within that library, returns
        ``FieldWriteResult("MISSING_LOCATOR")`` and writes nothing. Otherwise the
        delegated repository monotonic write yields ``UPDATED``, ``UNCHANGED``
        (equal), or ``STALE_VALUE`` (lower than the stored value). Operational
        failures propagate as the mapped domain exceptions
        (``RetryableDatabaseError``, ``AmbiguousCommitError``,
        ``DatabaseStateError``); they are raised, not returned as
        ``FieldWriteResult`` statuses. No row, storage id, SQLSTATE, or session
        detail crosses this facade.
        """
        if (
            not isinstance(song, SongIdentity)
            or not isinstance(modified_time_ms, int)
            or isinstance(modified_time_ms, bool)
        ):
            return FieldWriteResult("INVALID_VALUE")
        if modified_time_ms < 0:
            return FieldWriteResult("INVALID_VALUE")
        if file_size is not None and (not isinstance(file_size, int) or isinstance(file_size, bool) or file_size < 0):
            return FieldWriteResult("INVALID_VALUE")
        library_id = self._try_resolve_library_identity(song.library)
        if library_id is None:
            return FieldWriteResult("MISSING_LOCATOR")
        return FieldWriteResult(
            self._song_repo.set_modified_time_by_locator(
                library_id, song.normalized_path, modified_time_ms, file_size=file_size
            )
        )

    def set_last_tagged(self, song: SongIdentity, tagged_at_ms: int) -> FieldWriteResult:
        """Set a song's stored last-tagged timestamp addressed by its locator.

        Pre-SQL validation: a non-``SongIdentity`` song, a non-``int``/``bool``
        value, or a negative timestamp returns ``FieldWriteResult("INVALID_VALUE")``
        without touching the session. A locator whose owning library does not
        resolve, or whose song does not resolve within that library, returns
        ``FieldWriteResult("MISSING_LOCATOR")`` and writes nothing. Otherwise the
        delegated repository monotonic write yields ``UPDATED``, ``UNCHANGED``
        (equal), or ``STALE_VALUE`` (lower than the stored value). Operational
        failures propagate as the mapped domain exceptions
        (``RetryableDatabaseError``, ``AmbiguousCommitError``,
        ``DatabaseStateError``); they are raised, not returned as
        ``FieldWriteResult`` statuses. No row, storage id, SQLSTATE, or session
        detail crosses this facade.
        """
        if not isinstance(song, SongIdentity) or not isinstance(tagged_at_ms, int) or isinstance(tagged_at_ms, bool):
            return FieldWriteResult("INVALID_VALUE")
        if tagged_at_ms < 0:
            return FieldWriteResult("INVALID_VALUE")
        library_id = self._try_resolve_library_identity(song.library)
        if library_id is None:
            return FieldWriteResult("MISSING_LOCATOR")
        return FieldWriteResult(
            self._song_repo.set_last_tagged_by_locator(library_id, song.normalized_path, tagged_at_ms)
        )

    def set_chromaprint(self, song: SongIdentity, value: ChromaprintValue) -> FieldWriteResult:
        """Guarded chromaprint replacement addressed by the song's locator.

        Pre-SQL validation: a non-``SongIdentity`` song or a non-``ChromaprintValue``
        value returns ``FieldWriteResult("INVALID_VALUE")`` without touching the
        session; ``ChromaprintValue`` itself rejects blank/whitespace values,
        blank validation/provenance metadata, and the mutually exclusive
        ``expected_absent`` / ``expected_value`` pair before any write. A locator whose owning library
        does not resolve, or whose song does not resolve within that library,
        returns ``FieldWriteResult("MISSING_LOCATOR")`` and writes nothing.
        Otherwise the delegated repository guarded replacement yields ``UPDATED``,
        ``UNCHANGED``, or ``STALE_VALUE`` according to the caller's
        ``expected_absent``/``expected_value`` precondition. Operational failures
        propagate as the mapped domain exceptions (``RetryableDatabaseError``,
        ``AmbiguousCommitError``, ``DatabaseStateError``); they are raised, not
        returned as ``FieldWriteResult`` statuses. No row, storage id, SQLSTATE,
        or session detail crosses this facade.
        """
        if not isinstance(song, SongIdentity) or not isinstance(value, ChromaprintValue):
            return FieldWriteResult("INVALID_VALUE")
        library_id = self._try_resolve_library_identity(song.library)
        if library_id is None:
            return FieldWriteResult("MISSING_LOCATOR")
        return FieldWriteResult(
            self._song_repo.set_chromaprint_by_locator(
                library_id,
                song.normalized_path,
                value.value,
                expected_value=value.expected_value,
                expected_absent=value.expected_absent,
            )
        )

    # ------------------------------------------------------------------
    # Song hydration (transactional intent)
    # ------------------------------------------------------------------

    def refresh_hydrated_song(
        self, song: SongIdentity, input: HydrateSongInput, modified_time_ms: int, file_size: int
    ) -> None:
        """Refresh file-derived projections without changing hydration state.

        The refresh is an atomic persistence intent that replaces tag edges,
        updates supplied metadata/duration fields, and records the observed
        modified time and size. It is admitted only while the owning library is not
        actively writing tags; the lifecycle guard is held in the same
        repository unit of work as the mutation. Unlike :meth:`hydrate_song`,
        it does not transition ``not_hydrated`` to ``hydrated``.

        Args:
            song: Semantic locator identifying the song to refresh.
            input: Already-parsed file metadata and tag payload.
            modified_time_ms: Observed filesystem modification time in epoch
                milliseconds.
            file_size: Observed file size in bytes.

        Raises:
            LibraryOperationConflict: If tag writing is active for the owning
                library.
        """
        self._song_hydration_repo.refresh_hydrated_song(song, input, modified_time_ms, file_size)

    def hydrate_song(self, song: SongIdentity, input: HydrateSongInput) -> None:
        """Hydrate a single song atomically from an already-parsed input.

        The song is addressed by its semantic locator; persistence resolves
        the locator to its private row key internally.

        Owns the complete logical unit of work: parsed ``nom:`` tags,
        entity/tag relationships, the accepted-but-ignored metadata-cache
        fields (never persisted, ADR-045), the optional one-shot duration,
        and the ``not_hydrated`` → ``hydrated`` state transition are
        written in one shared-session transaction and committed together.
        Any failure rolls back the entire unit, so a song is never left
        partially hydrated.

        Idempotent for repeated inputs: re-running the same input produces
        the same persisted assignments without side effects.

         This method owns its transaction boundary; callers must not manage
         transactions. Hydration is admitted only while the owning library is
         not actively writing tags; the lifecycle guard and all hydration
         mutations share the same atomic repository unit of work.

         Args:
             song: Semantic locator identifying the song to hydrate.
            input: Fully-parsed hydration payload (see
                :class:`HydrateSongInput`). Values must already be
                extracted/parsed — persistence never calls extraction.

        """
        self._song_hydration_repo.hydrate_song(song, input)

    def hydrate_songs_batch(
        self,
        inputs: Sequence[tuple[SongIdentity, HydrateSongInput]],
        *,
        chunk_size: int = 100,
    ) -> int:
        """Hydrate a batch of locator-addressed songs, committing each bounded chunk atomically.

        Owns the complete logical unit of work per chunk. Each chunk of up
        to *chunk_size* inputs is committed as one shared-session
        transaction; a failure rolls back only its own chunk. Returns the
        number of inputs successfully committed.

        Idempotent for repeated inputs and harmless for duplicate values and
        duplicate song IDs within the batch.

        This method owns its transaction boundaries; callers must not manage
        transactions.

        Args:
            inputs: Locator-addressed hydration intents as
                ``(song_identity, payload)`` pairs.
            chunk_size: Maximum inputs per atomic chunk. Each chunk runs as
                set-based persistence, never per-song/per-tag lookups.

        """
        return self._song_hydration_repo.hydrate_songs_batch(inputs, chunk_size=chunk_size)

    def remove_song(self, command: SongRemoval) -> bool:
        """Remove one song addressed by its natural locator (ADR-048).

        ``command.song_identity`` is the mutable SongLocator ``SongIdentity``;
        the owning library's storage id and the generated ``songs.id`` are
        resolved privately and consumed only by the private delete. FK CASCADE
        handles derived streams and vectors.

        Returns ``True`` when the song was found and removed, ``False`` when the
        locator no longer resolves (missing library or song) — a deterministic
        miss, never an error and never an integer fallback.
        """
        identity = command.song_identity
        library_id = self._try_resolve_library_identity(identity.library)
        if library_id is None:
            return False
        row = self._song_repo.get_song_by_normalized_path(library_id, identity.normalized_path)
        if row is None:
            return False
        self._song_repo.delete_song(int(row["id"]))
        return True

    def remove_song_by_path(self, path: str, library: Library) -> None:
        """Remove a song by path within its owning library.

        Path is only unique together with the library; requiring the ``Library``
        here prevents an ambiguous path from selecting another library's song.
        The song is located by resolving the library's private row id and its
        physical ``path``; the generated song row id is consumed only by the
        private delete and never crosses this facade (ADR-048).
        """
        library_id = self._resolve_library_id(library)
        row = self._song_repo.get_song_by_path(path, library_id)
        if row is None:
            return
        self._song_repo.delete_song(int(row["id"]))

    def remove_songs_by_paths(self, library: Library, paths: list[str]) -> int:
        """Remove the library's songs at the given physical paths in one statement.

        Set-based counterpart of :meth:`remove_song_by_path`: the library is
        resolved once and the rows are deleted by ``(library, path)`` together, so
        a path shared with another library never touches that library's song.
        Returns the number of songs removed; paths with no row are skipped.
        Callers bound the list (``SONG_DELETE_BATCH``).
        """
        if not paths:
            return 0
        library_id = self._resolve_library_id(library)
        return self._song_repo.delete_songs_by_paths(library_id, paths)

    def list_existing_song_paths(self, library: Library, paths: list[str]) -> list[str]:
        """Return paths that already have rows in the given library."""
        library_id = self._resolve_library_id(library)
        return self._song_repo.list_existing_song_paths(library_id, paths)

    def list_song_stat_facts(self, library: Library) -> dict[str, tuple[int, int]]:
        """Return ``normalized_path -> (modified_time, file_size)`` for a library's songs, without full rows."""
        library_id = self._resolve_library_id(library)
        return self._song_repo.list_song_stat_facts(library_id)

    # ------------------------------------------------------------------
    # Folder operations
    # ------------------------------------------------------------------

    def get_folder(self, library: Library, folder_path: str) -> LibraryFolder | None:
        """Return one folder identified by its library-relative path.

        The library natural key and relative path are the complete caller-facing
        identity. Storage folder ids and parent foreign keys remain inside the
        repository boundary.
        """
        library_id = self._resolve_library_id(library)
        return self._folder_repo.get_folder_by_path(library_id, folder_path)

    def list_folders_for_library(self, library: Library) -> list[LibraryFolder]:
        """Return all folders linked to a library as domain values."""
        library_id = self._resolve_library_id(library)
        return self._folder_repo.list_folders_for_library(library_id)

    def add_library_folder(self, library: Library, folder: LibraryFolder) -> LibraryFolder:
        """Create a folder and return the persisted domain value."""
        library_id = self._resolve_library_id(library)
        self._folder_repo.add_library_folder(library_id, self._folder_payload(library_id, folder))
        persisted = self._folder_repo.get_folder_by_path(library_id, folder.path)
        if persisted is None:
            raise LookupError(f"Folder {folder.path!r} was not persisted for library {library.name!r}")
        return persisted

    def replace_library_folder(self, library: Library, folder_path: str, folder: LibraryFolder) -> LibraryFolder:
        """Atomically replace one folder identified by its relative path.

        The replacement value must retain the path used for identification;
        changing a path is a distinct add/remove operation. Storage ids and
        parent foreign keys are resolved inside this facade.

        Raises ``LookupError`` when no folder exists at ``folder_path`` for the
        library. Returns the persisted replacement domain value.
        """
        if folder.path != folder_path:
            raise ValueError("folder_path must match folder.path for a path-identified replacement")
        library_id = self._resolve_library_id(library)
        folder_id = self._folder_repo.get_folder_id_by_path(library_id, folder_path)
        if folder_id is None:
            raise LookupError(f"No folder at {folder_path!r} for library {library.name!r}")
        self._folder_repo.replace_library_folder(library_id, folder_id, self._folder_payload(library_id, folder))
        persisted = self._folder_repo.get_folder_by_path(library_id, folder_path)
        if persisted is None:
            raise LookupError(f"Folder {folder_path!r} was not persisted for library {library.name!r}")
        return persisted

    def remove_library_folder(self, library: Library, folder_path: str) -> None:
        """Remove a folder identified by its library-relative path.

        Missing folders are intentionally treated as an idempotent no-op.
        """
        library_id = self._resolve_library_id(library)
        folder_id = self._folder_repo.get_folder_id_by_path(library_id, folder_path)
        if folder_id is None:
            return
        self._folder_repo.remove_library_folder(library_id, folder_id)

    def save_library_folder(self, library: Library, folder: LibraryFolder) -> LibraryFolder:
        """Add the folder cache row, or replace the one at the same path (one indexed lookup)."""
        library_id = self._resolve_library_id(library)
        if self._folder_repo.get_folder_id_by_path(library_id, folder.path) is None:
            return self.add_library_folder(library, folder)
        return self.replace_library_folder(library, folder.path, folder)

    def advance_folder_mtime(
        self, library: Library, folder_path: str, *, expected_mtime: int, file_count: int, new_mtime: int
    ) -> bool:
        """Compare-and-set a cached folder mtime (see ``FolderRepository.advance_folder_mtime``)."""
        return self._folder_repo.advance_folder_mtime(
            self._resolve_library_id(library),
            folder_path,
            expected_mtime=expected_mtime,
            file_count=file_count,
            new_mtime=new_mtime,
        )

    def replace_library_folders(self, library: Library, folders: list[LibraryFolder]) -> None:
        """Replace all folders linked to a library.

        Path-stable reconciliation preserves each folder row id, so songs that
        reference folders by id keep their linkage across the replacement.
        """
        library_id = self._resolve_library_id(library)
        payloads = [self._folder_payload(library_id, folder) for folder in folders]
        self._folder_repo.replace_library_folders(library_id, payloads)

    def list_songs_for_folder(
        self,
        library: Library,
        folder_rel_path: str,
    ) -> list[Song]:
        """Return domain songs beneath a folder (prefix-recursive; at the library root, direct members only)."""
        library_id = self._resolve_library_id(library)
        return [song_row_to_domain(row) for row in self._song_repo.list_songs_for_folder(library_id, folder_rel_path)]

    def list_songs_in_exact_folder(
        self,
        library: Library,
        folder_rel_path: str,
    ) -> list[Song]:
        """Return domain songs that are direct members of exactly one folder of a library."""
        library_id = self._resolve_library_id(library)
        return [
            song_row_to_domain(row) for row in self._song_repo.list_songs_in_exact_folder(library_id, folder_rel_path)
        ]

    def list_songs_after_normalized_path(
        self,
        library: Library,
        *,
        after_normalized_path: str | None,
        limit: int,
    ) -> list[Song]:
        """Return one bounded ordered page of a library's songs for a maintenance sweep.

        Ordered by ``normalized_path`` with an exclusive *after_normalized_path*
        cursor, so callers page the library one bounded batch at a time. The
        owning library's storage id is resolved internally and never crosses this
        facade.
        """
        library_id = self._resolve_library_id(library)
        return [
            song_row_to_domain(row)
            for row in self._song_repo.list_songs_after_normalized_path(
                library_id,
                after_normalized_path=after_normalized_path,
                limit=limit,
            )
        ]

    def update_song_calibration_hashes(
        self,
        updates: Sequence[tuple[SongIdentity, str]],
    ) -> int:
        """Persist a batch of hashes atomically; stale locators are no-ops."""
        if not updates:
            return 0
        resolved: dict[int, str] = {}
        for identity, value in updates:
            song_id = self._resolve_song_id(identity)
            if song_id is not None:
                resolved[song_id] = value
        if not resolved:
            return 0
        return self._song_repo.update_song_calibration_hashes(resolved)

    # ------------------------------------------------------------------
    # Track matching and maintenance
    # ------------------------------------------------------------------

    def list_tracks_for_matching(
        self,
        library: Library,
        *,
        limit: int | None = None,
    ) -> list[Song]:
        """Return domain songs suitable for track matching, with optional limit."""
        library_id = self._resolve_library_id(library)
        return [song_row_to_domain(row) for row in self._song_repo.list_tracks_for_matching(library_id, limit=limit)]

    def prune_orphaned_songs(self) -> int:
        """Delete every song row that has no owning library row; return the count.

        Locator-free maintenance intent: an orphaned song has no resolvable
        ``SongIdentity`` because its owning library is already gone, so cleanup is
        necessarily addressed by a persistence-private row handle. This method
        resolves those handles privately and deletes each orphan's full derived set
        (FK CASCADE) without exposing a generated ``songs.id`` or ``library_id``.
        It returns only the number of rows removed, is distinct from the ordinary
        ``SongRemoval`` intent, and must not be used for user-addressed deletes.
        """
        orphan_ids = self._song_repo.list_orphaned_song_ids()
        for song_id in orphan_ids:
            self._song_repo.delete_song(int(song_id))
        return len(orphan_ids)

    def truncate_songs(self) -> None:
        """Remove all library-song rows."""
        return self._song_repo.truncate_songs()

    def truncate_song_links(self) -> None:
        """Remove all library-song membership records."""
        return self._song_repo.truncate_song_links()

    def truncate_folder_links(self) -> None:
        """Remove all library-folder membership records."""
        return self._folder_repo.truncate_folder_links()

    def truncate_folders(self) -> None:
        """Remove all library-folder rows."""
        return self._folder_repo.truncate_folders()
