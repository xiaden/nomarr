"""Library persistence facade — thin namespaced forwarder.

``LibraryDb`` is the caller-facing entry point for the library persistence
surface. It holds no logic of its own: every public method delegates to one
of four domain-identity sub-facades (``songs``, ``tags``, ``scans``,
``regions``) through namespaced domain forwarding, plus a public maintenance nested
sub-facade,
``db.library.maintenance``, for destructive whole-library resets. Callers
keep using ``db.library.method()`` unchanged.

"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.constants.move_detection import CHROMAPRINT_MATCH_LIMIT

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping, Sequence

    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.library_domain_dataclasses import (
        LibraryFolder,
        LibraryPipelineState,
        LibraryScan,
        LibraryUpdate,
    )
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
    from nomarr.helpers.dataclasses.song_dataclass import ChromaprintSongMatches, Song, SongTagMatch
    from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
    from nomarr.helpers.dataclasses.song_tag_dataclass import (
        NomTagCleanResult,
        RelinkResult,
        SongTagAssignment,
        TagCleanupResult,
        TagRef,
        TagUsage,
    )
    from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
    from nomarr.helpers.dto.format_conversion_dto import FlaggedSong
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput
    from nomarr.persistence.api.library_duplicates import LibraryDuplicatesDb
    from nomarr.persistence.api.library_regions import LibraryRegionsDb
    from nomarr.persistence.api.library_scans import LibraryScansDb
    from nomarr.persistence.api.library_songs import LibrarySongsDb
    from nomarr.persistence.api.library_tags import LibraryTagsDb
    from nomarr.persistence.database.library_reset_repo import LibraryResetRepo


class LibraryMaintenanceDb:
    """Maintenance reset surface for ``db.library.maintenance``.

    Destructive whole-library resets are an explicit maintenance act and are
    therefore kept out of the routine library intent surface on
    :class:`LibraryDb`. It is a public nested sub-facade of ``LibraryDb``, wired
    by :class:`Database`, mirroring ``db.ml.maintenance`` and ``db.app.maintenance``.

    It exposes only ``reset_library_data`` (AR-SDR-4): the repository owns the
    atomic transaction boundary; callers invoke the reset directly without any
    session-level wrapper.
    """

    def __init__(self, library_reset_repo: LibraryResetRepo) -> None:
        self._library_reset_repo = library_reset_repo

    def reset_library_data(self) -> None:
        """Atomically clear the documented global library reset data set.

        Thin delegation to :class:`LibraryResetRepo` — the caller never names
        tables, collections, song ids, row identifiers, or a deletion order, and
        receives no storage rows, counts, sessions, or transaction handles. Returns
        ``None``.
        """
        self._library_reset_repo.reset_library_data()


class LibraryDb:
    """Caller-facing library persistence facade (namespaced forwarder).

    Delegates each public method to the matching sub-facade: ``songs``
    (song/folder domain), ``tags`` (tag/song-tag domain), ``scans`` (scan
    lifecycle), ``regions`` (library/pipeline-state domain), plus the public
    nested ``maintenance`` sub-facade (destructive whole-library reset).
    """

    def __init__(
        self,
        *,
        session: scoped_session[Session],
        songs: LibrarySongsDb,
        tags: LibraryTagsDb,
        scans: LibraryScansDb,
        regions: LibraryRegionsDb,
        library_reset_repo: LibraryResetRepo | None = None,
        duplicates: LibraryDuplicatesDb | None = None,
    ) -> None:
        self._session = session
        self._songs = songs
        self._tags = tags
        self._scans = scans
        self._regions = regions
        # Destructive whole-library reset lives under ``maintenance``
        # (``db.library.maintenance.reset_library_data``), mirroring the
        # ``db.ml.maintenance`` / ``db.app.maintenance`` namespaces. ``Database``
        # supplies the shared-session ``LibraryResetRepo``; when not injected (legacy
        # unit-test construction sites), the reset repo is built from the facade's
        # own session so the surface is always present.
        if library_reset_repo is None:
            from nomarr.persistence.database.library_reset_repo import LibraryResetRepo

            library_reset_repo = LibraryResetRepo(self._session)
        self.maintenance = LibraryMaintenanceDb(library_reset_repo)
        # ``db.library.duplicates``: evidence of duplicate songs and the pairs the user has reviewed.
        if duplicates is None:
            from nomarr.persistence.api.library_duplicates import LibraryDuplicatesDb
            from nomarr.persistence.database.duplicate_repo import DuplicateRepository
            from nomarr.persistence.database.library_repo import LibraryRepository

            duplicates = LibraryDuplicatesDb(
                duplicate_repo=DuplicateRepository(self._session), library_repo=LibraryRepository(self._session)
            )
        self.duplicates: LibraryDuplicatesDb = duplicates

    @property
    def songs(self) -> LibrarySongsDb:
        """Song and folder sub-facade."""
        return self._songs

    @property
    def tags(self) -> LibraryTagsDb:
        """Tag and song-tag edge sub-facade."""
        return self._tags

    @property
    def scans(self) -> LibraryScansDb:
        """Scan lifecycle sub-facade."""
        return self._scans

    @property
    def regions(self) -> LibraryRegionsDb:
        """Library and pipeline-state sub-facade."""
        return self._regions

    # ------------------------------------------------------------------
    # Library / pipeline-state forwarding (regions)
    # ------------------------------------------------------------------

    def create_library(self, library: Library) -> Library:
        """Create a library and return the persisted ``Library``.

        Timestamps are supplied by persistence when absent on the input.
        """
        return self._regions.create_library(library)

    def get_library(self, library: Library) -> Library | None:
        """Get a library by its natural ``(name, root_path)`` identity."""
        return self._regions.get_library(library)

    def get_library_by_name(self, name: str) -> Library | None:
        """Get a library by its name."""
        return self._regions.get_library_by_name(name)

    def get_library_by_uuid(self, library_uuid: str) -> Library | None:
        """Get a library by its immutable ``library_uuid`` identity (ADR-048).

        The persistence-side anchor for SongLocator library resolution; integer
        ``libraries.id`` stays private to this layer.
        """
        return self._regions.get_library_by_uuid(library_uuid)

    def list_libraries(self, *, enabled_only: bool = False) -> list[Library]:
        """List all libraries, optionally filtering to enabled only."""
        return self._regions.list_libraries(enabled_only=enabled_only)

    def update_library(self, library: Library, changes: LibraryUpdate) -> Library:
        """Apply a typed ``LibraryUpdate`` and return the updated ``Library``."""
        return self._regions.update_library(library, changes)

    def remove_library(self, library: Library) -> bool:
        """Delete a library, returning True if it was found and deleted."""
        return self._regions.remove_library(library)

    def get_pipeline_state(self, library: Library) -> LibraryPipelineState:
        """Return the pipeline state for a library (defaults when no rows)."""
        return self._regions.get_pipeline_state(library)

    def admit_scan(self, library: Library) -> LibraryPipelineState:
        """Atomically admit scan-owned work for a library."""
        return self._regions.admit_scan(library)

    def assert_hydration_allowed(self, library: Library) -> None:
        return self.regions.assert_hydration_allowed(library)

    def assert_physical_write_allowed(self, library: Library) -> None:
        return self.regions.assert_physical_write_allowed(library)

    def admit_tag_write(self, library: Library) -> LibraryPipelineState:
        """Atomically admit DB-to-file tag writing for a library."""
        return self._regions.admit_tag_write(library)

    def change_write_mode(self, library: Library, file_write_mode: str) -> int:
        """Atomically persist a write mode and mark affected written tags stale."""
        return self._regions.change_write_mode(library, file_write_mode)

    def set_pipeline_axis(self, library: Library, axis: str, state: str) -> LibraryPipelineState:
        """Set one library pipeline axis and return the updated state."""
        return self._regions.set_pipeline_axis(library, axis, state)

    def get_libraries_in_axis_state(self, axis: str, state: str) -> list[Library]:
        """Return ``Library`` values whose pipeline axis equals ``state``."""
        return self._regions.get_libraries_in_axis_state(axis, state)

    def remove_pipeline_state(self, library: Library) -> None:
        """Remove all pipeline axes for a library."""
        self._regions.remove_pipeline_state(library)

    # ------------------------------------------------------------------
    # Song / folder forwarding (songs)
    # ------------------------------------------------------------------

    def get_song(self, identity: SongIdentity) -> Song | None:
        return self._songs.get_song(identity)

    def get_conversion(self, identity: SongIdentity) -> tuple[str | None, str | None] | None:
        return self._songs.get_conversion(identity)

    def set_conversion(self, identity: SongIdentity, *, source: str | None, reacquire: str | None) -> bool:
        return self._songs.set_conversion(identity, source=source, reacquire=reacquire)

    def set_conversion_if_unset(self, identity: SongIdentity, *, source: str, reacquire: str | None) -> bool:
        return self._songs.set_conversion_if_unset(identity, source=source, reacquire=reacquire)

    def dismiss_reacquire(self, identity: SongIdentity) -> list[SongIdentity]:
        return self._songs.dismiss_reacquire(identity)

    def dismiss_reacquire_album(self, identity: SongIdentity) -> list[SongIdentity]:
        return self._songs.dismiss_reacquire_album(identity)

    def list_conversion_groups(self) -> list[tuple[str, str | None]]:
        return self._songs.list_conversion_groups()

    def list_left_out_groups(self) -> list[tuple[str, int]]:
        return self._songs.list_left_out_groups()

    def apply_reacquire_reasons(self, reasons: Mapping[str, str | None]) -> int:
        return self._songs.apply_reacquire_reasons(reasons)

    def list_reacquire(
        self, limit_albums: int, *, offset: int = 0, reason: str | None = None, search: str = ""
    ) -> list[FlaggedSong]:
        return self._songs.list_reacquire(limit_albums, offset=offset, reason=reason, search=search)

    def get_song_by_path(self, path: str, library: Library) -> Song | None:
        return self._songs.get_song_by_path(path, library)

    def get_song_by_normalized_path(
        self,
        library: LibraryIdentity,
        normalized_path: str,
    ) -> Song | None:
        return self._songs.get_song_by_normalized_path(library, normalized_path)

    def find_song_by_path_any_library(self, path: str) -> Song | None:
        return self._songs.find_song_by_path_any_library(path)

    def list_songs_by_identity(self, identities: Sequence[SongIdentity]) -> list[Song]:
        return self._songs.list_songs_by_identity(identities)

    def list_songs(
        self, library: LibraryIdentity, *, limit: int | None = None, with_chromaprint: bool = True
    ) -> list[Song]:
        return self._songs.list_songs(library, limit=limit, with_chromaprint=with_chromaprint)

    def list_assessed_sources(self, library: LibraryIdentity) -> dict[str, str]:
        return self._songs.list_assessed_sources(library)

    def list_song_sizes(self, library: LibraryIdentity) -> list[tuple[str, int, float | None]]:
        return self._songs.list_song_sizes(library)

    def list_songs_with_state(
        self,
        state: str,
        *,
        library: LibraryIdentity | None = None,
        order_by_activity: bool = False,
        limit: int | None = None,
    ) -> list[SongStateCandidate]:
        return self._songs.list_songs_with_state(
            state,
            library=library,
            order_by_activity=order_by_activity,
            limit=limit,
        )

    def next_song_with_state(
        self,
        state: str,
        *,
        excluding_states: Sequence[str] = (),
        exclude_claimed: bool = False,
        library: LibraryIdentity | None = None,
    ) -> SongStateCandidate | None:
        return self._songs.next_song_with_state(
            state, excluding_states=excluding_states, exclude_claimed=exclude_claimed, library=library
        )

    def count_songs_with_state(
        self, state: str, *, excluding_states: Sequence[str] = (), library: LibraryIdentity | None = None
    ) -> int:
        return self._songs.count_songs_with_state(state, excluding_states=excluding_states, library=library)

    def search_song_page(
        self,
        *,
        text: str = "",
        artist: str | None = None,
        album: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[SongStateCandidate], int]:
        return self._songs.search_song_page(text=text, artist=artist, album=album, limit=limit, offset=offset)

    def list_songs_in_any_state(
        self,
        states: Sequence[str],
        *,
        library: LibraryIdentity,
        excluding_states: Sequence[str] = (),
        limit: int | None = None,
    ) -> list[SongStateCandidate]:
        return self._songs.list_songs_in_any_state(
            states, library=library, excluding_states=excluding_states, limit=limit
        )

    def count_songs_in_any_state(
        self, states: Sequence[str], *, library: LibraryIdentity, excluding_states: Sequence[str] = ()
    ) -> int:
        return self._songs.count_songs_in_any_state(states, library=library, excluding_states=excluding_states)

    def list_songs_with_state_among(
        self,
        state: str,
        *,
        library: LibraryIdentity,
        songs: Sequence[Song],
    ) -> list[SongStateCandidate]:
        return self._songs.list_songs_with_state_among(state, library=library, songs=songs)

    def count_songs(self, library: Library) -> int:
        return self._songs.count_songs(library)

    def count_recently_tagged(self, cutoff_ms: int) -> int:
        return self._songs.count_recently_tagged(cutoff_ms)

    def count_songs_for_library(self, library: Library) -> int:
        return self._songs.count_songs_for_library(library)

    def list_song_paths_in_all_states(self, states: Sequence[str], *, library: LibraryIdentity) -> list[str]:
        return self._songs.list_song_paths_in_all_states(states, library=library)

    def song_totals(self, library: Library | None = None) -> tuple[int, float, int]:
        return self._songs.song_totals(library)

    def count_library_folders(self, library: Library) -> int:
        return self._songs.count_library_folders(library)

    def find_library_song_by_chromaprint(
        self,
        library: Library,
        chromaprint: str,
    ) -> Song | None:
        """Find a library song by its Chromaprint fingerprint."""
        return self._songs.find_library_song_by_chromaprint(library, chromaprint)

    def list_library_songs_by_chromaprint(
        self,
        library: Library,
        chromaprint: str,
        *,
        limit: int = CHROMAPRINT_MATCH_LIMIT,
    ) -> ChromaprintSongMatches:
        """Forward bounded chromaprint matches with explicit completeness."""
        return self._songs.list_library_songs_by_chromaprint(library, chromaprint, limit=limit)

    def refresh_hydrated_song(
        self, song: SongIdentity, input: HydrateSongInput, modified_time_ms: int, file_size: int
    ) -> None:
        return self._songs.refresh_hydrated_song(song, input, modified_time_ms, file_size)

    def replace_song_for_reimport(self, song: SongIdentity, replacement: SongReplacementInput) -> SongIdentity:
        return self._songs.replace_song_for_reimport(song, replacement)

    def add_song_to_library(self, command: SongUpsertInput) -> SongIdentity:
        return self._songs.add_song_to_library(command)

    def add_songs_to_library_batch(self, commands: Sequence[SongUpsertInput]) -> list[SongIdentity]:
        """Forward the create-only, single-transaction atomic song batch upsert."""
        return self._songs.add_songs_to_library_batch(commands)

    def move_library_song(self, command: SongPathUpdate) -> SongIdentity | None:
        """Forward one atomic Song move to the songs intent facade (ADR-048).

        Thin root-facade forwarder: one persistence intent addressed by the source
        locator ``command.song_identity``. Returns the destination
        ``SongIdentity`` on success, or ``None`` when the source locator is
        stale/missing. No id, row, repository, session, or transaction is exposed.
        """
        return self._songs.move_library_song(command)

    def update_song_calibration_hashes(self, updates: Sequence[tuple[SongIdentity, str]]) -> int:
        return self._songs.update_song_calibration_hashes(updates)

    def set_modified_time(
        self, song: SongIdentity, modified_time_ms: int, *, file_size: int | None = None
    ) -> FieldWriteResult:
        return self._songs.set_modified_time(song, modified_time_ms, file_size=file_size)

    def set_last_tagged(self, song: SongIdentity, tagged_at_ms: int) -> FieldWriteResult:
        return self._songs.set_last_tagged(song, tagged_at_ms)

    def set_chromaprint(self, song: SongIdentity, value: ChromaprintValue) -> FieldWriteResult:
        return self._songs.set_chromaprint(song, value)

    def remove_song(self, command: SongRemoval) -> bool:
        return self._songs.remove_song(command)

    def remove_song_by_path(self, path: str, library: Library) -> None:
        return self._songs.remove_song_by_path(path, library)

    def remove_songs_by_paths(self, library: Library, paths: list[str]) -> int:
        return self._songs.remove_songs_by_paths(library, paths)

    def list_existing_song_paths(self, library: Library, paths: list[str]) -> list[str]:
        return self._songs.list_existing_song_paths(library, paths)

    def list_song_stat_facts(self, library: Library) -> dict[str, tuple[int, int]]:
        return self._songs.list_song_stat_facts(library)

    def get_folder(self, library: Library, folder_path: str) -> LibraryFolder | None:
        return self._songs.get_folder(library, folder_path)

    def list_folders_for_library(self, library: Library) -> list[LibraryFolder]:
        return self._songs.list_folders_for_library(library)

    def add_library_folder(self, library: Library, folder: LibraryFolder) -> LibraryFolder:
        return self._songs.add_library_folder(library, folder)

    def replace_library_folder(
        self,
        library: Library,
        folder_path: str,
        folder: LibraryFolder,
    ) -> LibraryFolder:
        return self._songs.replace_library_folder(library, folder_path, folder)

    def save_library_folder(self, library: Library, folder: LibraryFolder) -> LibraryFolder:
        return self._songs.save_library_folder(library, folder)

    def remove_library_folder(self, library: Library, folder_path: str) -> None:
        return self._songs.remove_library_folder(library, folder_path)

    def advance_folder_mtime(
        self, library: Library, folder_path: str, *, expected_mtime: int, file_count: int, new_mtime: int
    ) -> bool:
        return self._songs.advance_folder_mtime(
            library, folder_path, expected_mtime=expected_mtime, file_count=file_count, new_mtime=new_mtime
        )

    def replace_library_folders(self, library: Library, folders: list[LibraryFolder]) -> None:
        return self._songs.replace_library_folders(library, folders)

    def list_songs_for_folder(
        self,
        library: Library,
        folder_rel_path: str,
    ) -> list[Song]:
        return self._songs.list_songs_for_folder(library, folder_rel_path)

    def list_songs_in_exact_folder(
        self,
        library: Library,
        folder_rel_path: str,
    ) -> list[Song]:
        return self._songs.list_songs_in_exact_folder(library, folder_rel_path)

    def list_songs_after_normalized_path(
        self,
        library: Library,
        *,
        after_normalized_path: str | None,
        limit: int,
    ) -> list[Song]:
        return self._songs.list_songs_after_normalized_path(
            library,
            after_normalized_path=after_normalized_path,
            limit=limit,
        )

    def list_tracks_for_matching(self, library: Library, *, limit: int | None = None) -> list[Song]:
        return self._songs.list_tracks_for_matching(library, limit=limit)

    # ------------------------------------------------------------------
    # Maintenance forwarding (songs)
    # ------------------------------------------------------------------

    def prune_orphaned_songs(self) -> int:
        """Delete all songs whose owning library no longer exists; return count."""
        return self._songs.prune_orphaned_songs()

    def truncate_songs(self) -> None:
        return self._songs.truncate_songs()

    def truncate_song_links(self) -> None:
        return self._songs.truncate_song_links()

    def truncate_folder_links(self) -> None:
        return self._songs.truncate_folder_links()

    def truncate_folders(self) -> None:
        return self._songs.truncate_folders()

    # ------------------------------------------------------------------
    # Tag / song-tag forwarding (tags)
    # ------------------------------------------------------------------

    def get_tag(self, tag: TagRef) -> TagRef | None:
        return self._tags.get_tag(tag)

    def ensure_tag(self, tag: TagRef) -> TagRef:
        return self._tags.ensure_tag(tag)

    def list_tags_for_song(self, song: SongIdentity) -> tuple[SongTagAssignment, ...]:
        return self._tags.list_tags_for_song(song)

    def list_all_tag_names(self, limit: int | None) -> list[str]:
        return self._tags.list_all_tag_names(limit)

    def list_tags(
        self,
        *,
        name: str | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[TagRef, ...]:
        return self._tags.list_tags(name=name, search=search, limit=limit, offset=offset)

    def count_tags(self) -> int:
        return self._tags.count_tags()

    def count_tags_filtered(
        self,
        *,
        name: str | None = None,
        search: str | None = None,
    ) -> int:
        return self._tags.count_tags_filtered(name=name, search=search)

    def list_tags_with_song_count(
        self,
        *,
        name: str | None = None,
        search: str | None = None,
        namespace: str | None = None,
        limit: int = 100,
        offset: int = 0,
        most_used_first: bool = False,
    ) -> tuple[TagUsage, ...]:
        return self._tags.list_tags_with_song_count(
            name=name, search=search, namespace=namespace, limit=limit, offset=offset, most_used_first=most_used_first
        )

    def list_tag_name_summaries(self, *, name_prefix: str | None = None) -> dict[str, tuple[int, int]]:
        return self._tags.list_tag_name_summaries(name_prefix=name_prefix)

    def list_genre_tags_for_songs(self, songs: Sequence[SongIdentity]) -> tuple[SongTagAssignment, ...]:
        return self._tags.list_genre_tags_for_songs(songs)

    def list_song_tags_for_songs(
        self,
        songs: Sequence[SongIdentity],
        *,
        name_starts_with: str | None = None,
    ) -> Mapping[SongIdentity, tuple[SongTagAssignment, ...]]:
        return self._tags.list_song_tags_for_songs(songs, name_starts_with=name_starts_with)

    def count_songs_by_tag(self, tag_key: str, target_value: str, *, namespace: str = "default") -> int:
        return self._tags.count_songs_by_tag(tag_key, target_value, namespace=namespace)

    def count_songs_by_numeric_tag(self, tag_key: str, target_value: float | str, *, namespace: str = "default") -> int:
        return self._tags.count_songs_by_numeric_tag(tag_key, target_value, namespace=namespace)

    def find_songs_with_numeric_tag(
        self,
        identity: TagRef,
        *,
        limit: int | None,
        offset: int = 0,
    ) -> tuple[SongTagMatch, ...]:
        return self._tags.find_songs_with_numeric_tag(
            identity,
            limit=limit,
            offset=offset,
        )

    def find_songs_with_tag(
        self,
        identity: TagRef,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[Song, ...]:
        return self._tags.find_songs_with_tag(identity, limit=limit, offset=offset)

    def find_songs_with_tags(self, identities: Sequence[TagRef]) -> tuple[Song, ...]:
        return self._tags.find_songs_with_tags(identities)

    def find_songs_with_tag_contains(
        self,
        identity: TagRef,
        *,
        limit: int | None = None,
    ) -> tuple[Song, ...]:
        return self._tags.find_songs_with_tag_contains(identity, limit=limit)

    def find_songs_with_tag_pattern(
        self,
        tag_name: str,
        pattern: str,
        *,
        limit: int | None = None,
    ) -> tuple[Song, ...]:
        return self._tags.find_songs_with_tag_pattern(tag_name, pattern, limit=limit)

    def list_tag_values_by_song(
        self, names: Collection[str], *, namespace: str = "default"
    ) -> dict[SongIdentity, dict[str, tuple[str, ...]]]:
        return self._tags.list_tag_values_by_song(names, namespace=namespace)

    def tag_incidence(self, names: Collection[str], *, library: LibraryIdentity | None = None) -> TagIncidence:
        return self._tags.tag_incidence(names, library=library)

    def top_tags_by_song_count(
        self,
        *,
        limit: int,
        namespace: str | None = None,
        name: str | None = None,
        exclude_namespace: str | None = None,
    ) -> tuple[TagUsage, ...]:
        return self._tags.top_tags_by_song_count(
            limit=limit, namespace=namespace, name=name, exclude_namespace=exclude_namespace
        )

    def count_distinct_values_in_library(self, name: str, library: LibraryIdentity) -> int:
        return self._tags.count_distinct_values_in_library(name, library)

    def tag_values_by_song_signature(self, names: Collection[str], *, namespace: str = "default") -> tuple[int, int]:
        return self._tags.tag_values_by_song_signature(names, namespace=namespace)

    def find_songs_with_tag_values_ci(self, tag_name: str, values: Collection[str]) -> dict[str, tuple[Song, ...]]:
        return self._tags.find_songs_with_tag_values_ci(tag_name, values)

    def replace_song_tags(
        self,
        song: SongIdentity,
        assignments: Sequence[SongTagAssignment],
    ) -> None:
        return self._tags.replace_song_tags(song, assignments)

    def relink_tags(
        self,
        source: TagRef,
        target: TagRef,
        songs: Sequence[SongIdentity] | None = None,
    ) -> RelinkResult:
        return self._tags.relink_tags(source, target, songs=songs)

    def remove_song_tags(
        self,
        song: SongIdentity,
        identities: Sequence[TagRef] | None = None,
    ) -> None:
        return self._tags.remove_song_tags(song, identities)

    def list_tag_value_frequencies(self, tag_names: list[str], limit: int) -> dict[str, list[tuple[str, int]]]:
        return self._tags.list_tag_value_frequencies(tag_names, limit)

    # ------------------------------------------------------------------
    # Maintenance forwarding (tags)
    # ------------------------------------------------------------------

    def count_unowned_namespace_tags(self, namespace: str, keep: Callable[[str], bool]) -> tuple[int, int]:
        return self._tags.count_unowned_namespace_tags(namespace, keep)

    def remove_unowned_namespace_tags(self, namespace: str, keep: Callable[[str], bool]) -> NomTagCleanResult:
        return self._tags.remove_unowned_namespace_tags(namespace, keep)

    def admin_cleanup_orphaned_tags(self) -> TagCleanupResult:
        return self._tags.admin_cleanup_orphaned_tags()

    def delete_unused_tags(self, tags: Sequence[TagRef]) -> int:
        return self._tags.delete_unused_tags(tags)

    def admin_truncate_tags(self) -> None:
        return self._tags.admin_truncate_tags()

    def admin_truncate_song_tag_assignments(self) -> None:
        return self._tags.admin_truncate_song_tag_assignments()

    # ------------------------------------------------------------------
    # Scan forwarding (scans)
    # ------------------------------------------------------------------

    def get_scan(self, library: Library) -> LibraryScan | None:
        """Return the latest scan summary for a domain ``Library``."""
        return self._scans.get_scan(library)

    def get_latest_successful_scan(self, library: Library) -> LibraryScan | None:
        """Return the latest completed scan for a library."""
        return self._scans.get_latest_successful_scan(library)

    def start_scan(self, library: Library, scan_type: str, started_at: int) -> LibraryScan:
        """Start a scan and return its domain summary, never its row id."""
        return self._scans.start_scan(library, scan_type, started_at)

    def record_scan_progress(
        self,
        library: Library,
        *,
        heartbeat_at: int,
        status: str | None = None,
        progress: int | None = None,
        total: int | None = None,
        scan_error: str | None = None,
    ) -> None:
        self._scans.record_scan_progress(
            library,
            heartbeat_at=heartbeat_at,
            status=status,
            progress=progress,
            total=total,
            scan_error=scan_error,
        )

    def complete_scan(self, library: Library, finished_at: int) -> LibraryScan:
        """Complete the current scan and return its domain summary."""
        return self._scans.complete_scan(library, finished_at)

    def remove_scan(self, library: Library) -> None:
        """Remove the latest scan for a domain ``Library``."""
        return self._scans.remove_scan(library)

    def truncate_scan_records(self) -> None:
        """Remove all scan history through the administrative scan intent."""
        return self._scans.truncate_scan_records()
