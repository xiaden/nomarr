"""Tag sub-facade for the library persistence surface.

Holds all tag-domain (``tags`` table) and song-tag edge (``song_tags``
junction) intent methods. Wired into ``LibraryDb`` as its ``tags``
namespace.

Domain boundary for locator-addressed song-tag operations:

- Tags are addressed by ``TagRef(name, value, namespace)``, never by a
  database primary key.
- Songs are addressed by the existing ``SongIdentity``/``SongLocator`` shape: a
  UUID-bearing ``LibraryIdentity`` (``library_uuid``) plus a normalized
  library-relative path. Persistence resolves it internally to the storage song id.
- Read results are typed domain values (``TagRef``, ``SongTagAssignment``,
  ``TagUsage``, ``RelinkResult``, ``TagCleanupResult``) — no ``TagRow``,
  ``SongRow``, or raw ``dict`` projections leak to callers.
- Mutations resolve natural keys set-based and delegate transaction ownership
  to the repository layer; the facade exposes no transaction context.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.constants.db_batches import MOOD_WRITE_BATCH
from nomarr.helpers.constants.file_states import STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    HeadScore,
    MoodAssignments,
    MoodBatchResult,
    MoodReplacementCommand,
    MoodWriteResult,
    NomTagCleanResult,
    RelinkResult,
    SongTagAssignment,
    TagCleanupResult,
    TagRef,
    TagUsage,
    is_nomarr_owned_tag,
)
from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
from nomarr.persistence.mappers.song_tag_mapper import (
    song_from_row,
    song_tag_assignment_from_batch_row,
    song_tag_assignment_from_row,
    song_tag_match_from_row,
    tag_identity_from_row,
    tag_usage_from_row,
)
from nomarr.persistence.sql.song_id_pin import pinned_id, pinned_library_id, remember, remember_library


def _ordinary_namespace(namespace: str) -> str:
    """Normalize an empty ordinary namespace to the literal ``default``.

    ``tags`` rows are stored with ``namespace NOT NULL``; the ordinary
    namespace is the literal ``"default"``. ``TagRef`` normalizes blank
    ordinary namespaces to ``default`` at construction; natural keys built here
    are normalized again so no empty namespace can reach a stored
    ``(namespace, name, value)`` predicate.
    """
    return namespace or "default"


if TYPE_CHECKING:
    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.song_dataclass import Song, SongTagMatch
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.song_repo import SongRepository
    from nomarr.persistence.database.song_state_repo import SongStateRepository
    from nomarr.persistence.database.song_tag_repo import SongTagRepository
    from nomarr.persistence.database.tag_repo import TagRepository


class LibraryTagsDb:
    """Persistence sub-facade for tag and song-tag edge operations.

    Domain identity is the ``TagRef(name, value, namespace)`` tag key and the
    UUID-bearing ``SongIdentity``/``SongLocator`` (``library_uuid`` plus a
    normalized library-relative path). Tag and song rows are keyed by integer
    primary keys internally; callers address tags and songs exclusively by their
    domain identities.
    """

    def __init__(
        self,
        *,
        session: scoped_session[Session],
        tag_repo: TagRepository,
        song_tag_repo: SongTagRepository,
        song_repo: SongRepository,
        library_repo: LibraryRepository,
        song_state_repo: SongStateRepository,
    ) -> None:
        self._session = session
        self._song_state_repo = song_state_repo
        self._tag_repo = tag_repo
        self._song_tag_repo = song_tag_repo
        self._song_repo = song_repo
        self._library_repo = library_repo

    # ------------------------------------------------------------------
    # Identity helpers (set-based; never leak storage ids to callers)
    # ------------------------------------------------------------------

    def _resolve_song_id(self, song: SongIdentity) -> int | None:
        """Resolve one song locator to its storage id, or ``None`` if absent.

        ``SongIdentity.library`` is a UUID-bearing ``LibraryIdentity`` (ADR-048), so it
        is first resolved to a library primary key by ``library_uuid``, then the
        song's normalized path is resolved within that library. The integer id
        never crosses this facade.
        """
        pinned = pinned_id(song)
        if pinned is not None:
            return pinned
        library_id = pinned_library_id(song.library.library_uuid)
        if library_id is None:
            library_row = self._library_repo.get_library_by_uuid(song.library.library_uuid)
            if library_row is None:
                return None
            library_id = int(library_row["id"])
            remember_library(song.library.library_uuid, library_id)
        row = self._song_repo.get_song_by_normalized_path(library_id, song.normalized_path)
        return remember(song, row["id"] if row is not None else None)

    def _resolve_song_ids_map(self, songs: Sequence[SongIdentity]) -> dict[SongIdentity, int]:
        """Resolve a batch of song locators to storage ids, keyed by identity.

        Set-based: libraries are resolved by ``library_uuid`` in one query and
        songs in one query — no per-song/per-library SQL loop in the facade.
        """
        if not songs:
            return {}
        known = {s: pinned for s in songs if (pinned := pinned_id(s)) is not None}
        if len(known) == len(set(songs)):
            return known
        library_uuid_map = self._library_repo.get_library_ids_by_uuids(list({s.library.library_uuid for s in songs}))
        for library_uuid, library_id in library_uuid_map.items():
            remember_library(library_uuid, library_id)
        resolved = [s for s in songs if s.library.library_uuid in library_uuid_map]
        song_id_map = self._song_repo.get_song_ids_by_normalized_paths(
            [(library_uuid_map[s.library.library_uuid], s.normalized_path) for s in resolved]
        )
        resolved_ids = {
            s: song_id_map[(library_uuid_map[s.library.library_uuid], s.normalized_path)]
            for s in resolved
            if (library_uuid_map[s.library.library_uuid], s.normalized_path) in song_id_map
        }
        for s, song_id in resolved_ids.items():
            remember(s, song_id)
        return resolved_ids

    def _resolve_song_ids(self, songs: Sequence[SongIdentity]) -> list[int]:
        """Resolve a batch of song natural keys to storage ids (set-based)."""
        return list(self._resolve_song_ids_map(songs).values())

    # ------------------------------------------------------------------
    # Tag lookups
    # ------------------------------------------------------------------

    def get_tag(self, identity: TagRef) -> TagRef | None:
        """Find a tag by its complete domain identity, never exposing its database ID.

        Matches the full ``(name, value, namespace)`` natural key exactly. The
        identity is resolved set-based via ``get_tag_ids_by_identities`` (not the
        value-blind name+namespace-only fetch), then the
        matching row is read by primary key, so a shared ``(name, namespace)``
        pair with multiple values resolves to the exact tag for each value and
        ``None`` for a non-matching value.
        """
        namespace = _ordinary_namespace(identity.namespace)
        tag_ids = self._tag_repo.get_tag_ids_by_identities(
            [{"namespace": namespace, "name": identity.name, "value": str(identity.value)}]
        )
        key = (namespace, identity.name, str(identity.value))
        tag_id = tag_ids.get(key)
        if tag_id is None:
            return None
        rows = self._tag_repo.get_tags_by_ids([tag_id])
        if not rows:
            return None
        row = rows[0]
        return TagRef(name=row["name"], value=row["value"], namespace=row["namespace"])

    def ensure_tag(self, identity: TagRef) -> TagRef:
        """Find or create a tag identified by its domain identity, returning it (never an ID)."""
        self._tag_repo.get_or_create_tag(identity.name, str(identity.value), identity.namespace)
        return identity

    def list_tags_for_song(self, song: SongIdentity) -> tuple[SongTagAssignment, ...]:
        """Return domain tag assignments for a song identified by its natural key.

        Empty tuple when the song does not exist or has no tags.
        """
        song_id = self._resolve_song_id(song)
        if song_id is None:
            return ()
        rows = self._song_tag_repo.get_tags_for_song(song_id)
        return tuple(song_tag_assignment_from_row(r, song=song) for r in rows)

    def list_all_tag_names(self, limit: int | None) -> list[str]:
        """Return distinct tag names, up to the given limit."""
        return self._tag_repo.list_all_tag_names(limit=limit)

    def list_tags(
        self,
        *,
        name: str | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[TagRef, ...]:
        """Return domain tag identities, optionally filtered by exact name and value search."""
        rows = self._tag_repo.list_tags(name=name, search=search, limit=limit, offset=offset)
        return tuple(tag_identity_from_row(r) for r in rows)

    def count_tags(self) -> int:
        """Return the total number of tag rows."""
        return self._tag_repo.count_tags()

    def count_tags_filtered(
        self,
        *,
        name: str | None = None,
        search: str | None = None,
    ) -> int:
        """Count tags matching name/search filters."""
        return self._tag_repo.count_tags_filtered(name=name, search=search)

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
        """List tags with pre-computed song counts as typed ``TagUsage`` values."""
        rows = self._tag_repo.list_tags_with_song_count(
            name=name, search=search, namespace=namespace, limit=limit, offset=offset, most_used_first=most_used_first
        )
        return tuple(tag_usage_from_row(r) for r in rows)

    def list_tag_name_summaries(self, *, name_prefix: str | None = None) -> dict[str, tuple[int, int]]:
        """``{name: (distinct values, song assignments)}`` for every tag name, optionally by prefix."""
        return {
            name: (values, songs) for name, values, songs in self._tag_repo.tag_name_summaries(name_prefix=name_prefix)
        }

    def list_genre_tags_for_songs(
        self,
        songs: Sequence[SongIdentity],
    ) -> tuple[SongTagAssignment, ...]:
        """Return genre tags assigned to any of the given songs (domain assignments)."""
        song_ids = self._resolve_song_ids(songs)
        if not song_ids:
            return ()
        rows = self._song_tag_repo.get_genre_tags_for_songs(song_ids)
        return tuple(song_tag_assignment_from_row(r) for r in rows)

    def list_song_tags_for_songs(
        self,
        songs: Sequence[SongIdentity],
        *,
        name_starts_with: str | None = None,
    ) -> dict[SongIdentity, tuple[SongTagAssignment, ...]]:
        """Return tags for many songs, grouped by domain song identity.

        Uses a single batch read for all supplied songs. When ``name_starts_with``
        is provided, only tags whose names start with that prefix are included.
        Empty mapping when no songs resolve or none have tags.
        """
        song_ids_by_identity = self._resolve_song_ids_map(songs)
        if not song_ids_by_identity:
            return {}
        rows = self._song_tag_repo.get_tags_for_songs_batch(
            list(song_ids_by_identity.values()),
            name_starts_with=name_starts_with,
        )
        song_by_id = {song_id: ident for ident, song_id in song_ids_by_identity.items()}
        grouped: dict[SongIdentity, list[SongTagAssignment]] = {ident: [] for ident in song_ids_by_identity}
        for row in rows:
            song_id = row.get("song_id")
            identity = song_by_id.get(song_id) if isinstance(song_id, int) else None
            if identity is None:
                continue
            grouped[identity].append(song_tag_assignment_from_batch_row(row, identity))
        return {ident: tuple(assignments) for ident, assignments in grouped.items()}

    def count_songs_by_tag(self, tag_key: str, target_value: str, *, namespace: str = "default") -> int:
        """Count songs that have a tag with the given key and value in *namespace*."""
        return self._song_tag_repo.count_songs_by_tag(tag_key, target_value, namespace=namespace)

    def count_songs_by_numeric_tag(self, tag_key: str, target_value: float | str, *, namespace: str = "default") -> int:
        """Count distinct songs with a numeric *tag_key* tag in *namespace*.

        Delegates to the uncapped ``COUNT(DISTINCT song_id)`` repository intent,
        which uses the same tag-key, namespace, and safe-numeric predicate as
        the paged numeric search (no edge limit, no dependence on the paged
        query).
        """
        return self._song_tag_repo.count_songs_by_numeric_tag(tag_key, target_value, namespace=namespace)

    def find_songs_with_numeric_tag(
        self,
        identity: TagRef,
        *,
        limit: int | None,
        offset: int = 0,
    ) -> tuple[SongTagMatch, ...]:
        """Search songs with a numeric tag and return domain match objects."""
        rows = self._song_tag_repo.search_songs_by_numeric_tag(
            identity.name,
            str(identity.value),
            namespace=_ordinary_namespace(identity.namespace),
            limit=limit,
            offset=offset,
        )
        return tuple(song_tag_match_from_row(row) for row in rows)

    def find_songs_with_tag(
        self,
        identity: TagRef,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[Song, ...]:
        """Search for domain songs with an exact tag key/value match."""
        return tuple(
            song_from_row(row)
            for row in self._song_tag_repo.search_songs_by_tag(
                identity.name,
                str(identity.value),
                namespace=_ordinary_namespace(identity.namespace),
                limit=limit,
                offset=offset,
            )
        )

    def find_songs_with_tags(self, identities: Sequence[TagRef]) -> tuple[Song, ...]:
        """Search for domain songs carrying any of the exact tag key/value matches, in one statement."""
        return tuple(
            song_from_row(row)
            for row in self._song_tag_repo.search_songs_by_tag_identities(
                [(_ordinary_namespace(i.namespace), i.name, str(i.value)) for i in identities]
            )
        )

    def find_songs_with_tag_contains(
        self,
        identity: TagRef,
        *,
        limit: int | None = None,
    ) -> tuple[Song, ...]:
        """Return domain songs whose tag value contains ``identity.value`` (ILIKE substring)."""
        return tuple(
            song_from_row(row)
            for row in self._song_tag_repo.search_songs_by_tag_contains(
                identity.name,
                str(identity.value),
                namespace=_ordinary_namespace(identity.namespace),
                limit=limit,
            )
        )

    def find_songs_with_tag_pattern(
        self,
        tag_name: str,
        pattern: str,
        *,
        limit: int | None = None,
    ) -> tuple[Song, ...]:
        """Return domain songs whose tag value matches an ILIKE *pattern*.

        Ordinary name-only pattern search: entity tag names (artist/album/
        title/…) are always looked up in the ``default`` namespace. This is not
        an exact identity-equality claim; it is a value-pattern projection.
        """
        return tuple(
            song_from_row(row)
            for row in self._song_tag_repo.search_songs_by_tag_pattern(
                tag_name, pattern, namespace="default", limit=limit
            )
        )

    def list_tag_values_by_song(
        self, names: Collection[str], *, namespace: str = "default"
    ) -> dict[SongIdentity, dict[str, tuple[str, ...]]]:
        """Every song's values for the tag *names* in *namespace* (``default`` unless given), in one read.

        Songs are keyed by library UUID + normalized path only (no library name
        or root), the same keys ``db.ml.list_cold_vectors`` uses, so the two
        line up. Songs carrying none of *names* are absent.
        """
        songs, tags, song_ids, tag_ids = self._song_tag_repo.list_values_by_song(names, namespace=namespace)
        by_id: dict[int, dict[str, list[str]]] = {}
        for song_id, tag_id in zip(song_ids, tag_ids, strict=True):
            name, value = tags[tag_id]
            by_id.setdefault(song_id, {}).setdefault(name, []).append(value)
        libraries = {uuid: LibraryIdentity(library_uuid=uuid) for uuid in {uuid for uuid, _ in songs.values()}}
        return {
            SongIdentity(library=libraries[songs[song_id][0]], normalized_path=songs[song_id][1]): {
                name: tuple(values) for name, values in by_name.items()
            }
            for song_id, by_name in by_id.items()
            if song_id in songs  # removed between the two reads
        }

    def tag_incidence(self, names: Collection[str], *, library: LibraryIdentity | None = None) -> TagIncidence:
        """Which songs carry tags named *names* (any namespace), optionally within one library."""
        rows, song_ids, tag_ids = self._song_tag_repo.tag_incidence(
            names, library_uuid=None if library is None else library.library_uuid
        )
        tags = tuple(TagRef(name=name, value=value, namespace=namespace) for _, namespace, name, value in rows)
        if not song_ids:
            empty = np.zeros(0, dtype=np.int32)
            return TagIncidence(tags=tags, song_index=empty, tag_index=empty, song_count=0)
        unique_songs, song_index = np.unique(np.asarray(song_ids, dtype=np.int64), return_inverse=True)
        column_ids = np.asarray([row[0] for row in rows], dtype=np.int64)
        by_id = np.argsort(column_ids)
        tag_index = by_id[np.searchsorted(column_ids, np.asarray(tag_ids, dtype=np.int64), sorter=by_id)]
        return TagIncidence(
            tags=tags,
            song_index=song_index.astype(np.int32),
            tag_index=tag_index.astype(np.int32),
            song_count=len(unique_songs),
        )

    def top_tags_by_song_count(
        self,
        *,
        limit: int,
        namespace: str | None = None,
        name: str | None = None,
        exclude_namespace: str | None = None,
    ) -> tuple[TagUsage, ...]:
        """The *limit* most-assigned matching tags plus any tied with the last; unordered."""
        rows = self._song_tag_repo.top_tags_by_song_count(
            limit=limit, namespace=namespace, name=name, exclude_namespace=exclude_namespace
        )
        return tuple(tag_usage_from_row(r) for r in rows)

    def count_tag_co_occurrence(
        self,
        x_specs: Sequence[tuple[str, str | None]],
        y_specs: Sequence[tuple[str, str | None]],
        library: LibraryIdentity | None = None,
    ) -> list[list[int]]:
        """``matrix[j][i]`` = songs carrying both ``x_specs[i]`` and ``y_specs[j]``, counted in SQL.

        A spec is ``(name, value)`` as in the repository: ``value`` ``None`` is any value.
        An unknown library counts nothing.
        """
        library_id: int | None = None
        if library is not None:
            row = self._library_repo.get_library_by_uuid(library.library_uuid)
            if row is None:
                return [[0] * len(x_specs) for _ in y_specs]
            library_id = int(row["id"])
        unique = list(dict.fromkeys([*x_specs, *y_specs]))
        index = {spec: i for i, spec in enumerate(unique)}
        counts = self._song_tag_repo.count_tag_co_occurrence(
            unique, [index[s] for s in x_specs], [index[s] for s in y_specs], library_id=library_id
        )
        return [[counts.get((index[xs], index[ys]), 0) for xs in x_specs] for ys in y_specs]

    def count_distinct_values_in_library(self, name: str, library: LibraryIdentity) -> int:
        """Distinct values of tag *name* among one library's songs (0 for an unknown library)."""
        row = self._library_repo.get_library_by_uuid(library.library_uuid)
        return 0 if row is None else self._song_tag_repo.count_distinct_values_in_library(name, int(row["id"]))

    def tag_values_by_song_signature(self, names: Collection[str], *, namespace: str = "default") -> tuple[int, int]:
        """A cheap fingerprint of ``list_tag_values_by_song`` for the same arguments: equal ones mean the same answer."""
        return self._song_tag_repo.values_by_song_signature(names, namespace=namespace)

    def find_songs_with_tag_values_ci(
        self,
        tag_name: str,
        values: Collection[str],
    ) -> dict[str, tuple[Song, ...]]:
        """Songs per lower-cased value, for ``default``-namespace *tag_name* values equal to any of *values* ignoring case.

        The batch form of an ILIKE search without wildcards: one query for many
        values. Keys are ``str.lower()`` of the stored value; a stored value
        that Postgres and Python lower-case differently is not found.
        """
        wanted = {value.lower() for value in values}
        found: dict[str, list[Song]] = {}
        for value, row in self._song_tag_repo.search_songs_by_tag_values_ci(tag_name, wanted, namespace="default"):
            key = value.lower()
            if key in wanted:
                found.setdefault(key, []).append(song_from_row(row))
        return {key: tuple(songs) for key, songs in found.items()}

    # ------------------------------------------------------------------
    # Song-tag mutations
    # ------------------------------------------------------------------

    def replace_song_tags(
        self,
        song: SongIdentity,
        assignments: Sequence[SongTagAssignment],
    ) -> None:
        """Replace all tag associations for a song.

        Resolves tag natural keys set-based (no per-tag SQL loop) and delegates
        the delete-and-insert to the repository's short-owned transaction. A
        ``song`` that does not exist is a no-op.
        """
        song_id = self._resolve_song_id(song)
        if song_id is None:
            return
        # The mood owner's tiers and head scores are never part of an edit: the caller read the
        # song earlier, and analysis may have published newer ones since.
        assignments = [a for a in assignments if not (a.namespace == "nom" and is_nomarr_owned_tag(a.name))]
        tag_rows = [
            {"namespace": _ordinary_namespace(a.namespace), "name": a.name, "value": str(a.value)} for a in assignments
        ]
        tag_ids = self._tag_repo.get_or_create_tags_batch(tag_rows)
        edges = [
            {
                "song_id": song_id,
                "tag_id": tag_ids[(_ordinary_namespace(a.namespace), a.name, str(a.value))],
                "confidence": a.confidence,
                "source": a.source,
            }
            for a in assignments
        ]
        # Repo-owned short transaction: commits the pending tag inserts from
        # get_or_create_tags_batch together with the edge replacement.
        self._song_tag_repo.replace_song_tags(song_id, edges, keep_nomarr_owned=True)

    def replace_mood_tags(
        self,
        song: SongIdentity,
        assignments: MoodAssignments | None,
        calibration_version: str,
        head_scores: tuple[HeadScore, ...] = (),
    ) -> MoodWriteResult:
        """Replace one song's mood tiers, head scores and calibration version in one owner transaction."""
        command = MoodReplacementCommand(
            song=song, assignments=assignments, calibration_version=calibration_version, head_scores=head_scores
        )
        result = self.replace_mood_tags_batch((command,))
        published = (
            LibraryTagsDb._mood_value_count(assignments) + len(head_scores)
            if result.status in {"UPDATED", "UNCHANGED"}
            else 0
        )
        return MoodWriteResult(result.status, published)

    @staticmethod
    def _mood_value_count(assignments: MoodAssignments | None) -> int:
        """Count canonical mood values published by a replacement (0 for ``None``)."""
        if assignments is None:
            return 0
        return sum(len(values) for _tier, values in assignments.tiers)

    def replace_mood_tags_batch(
        self,
        commands: Sequence[MoodReplacementCommand],
    ) -> MoodBatchResult:
        """Validate a bounded mood batch and delegate the complete intent once.

        Tier-3 semantic owner only: input validation and duplicate-locator
        rejection happen before any SQL, and the complete batch intent is
        delegated to the Tier-2 tag repository in exactly one call. Any repeated
        ``SongIdentity`` in one batch is rejected (the whole batch returns
        ``INVALID_VALUE`` with no mutation); duplicates are never folded. The
        repository owns locator resolution, mood/marker SQL, the single
        transaction, commit/rollback, exception mapping, poisoned-session
        disposal, and bounded retry.
        """
        try:
            normalized = LibraryTagsDb._normalize_mood_commands(commands)
        except TypeError, ValueError:
            return MoodBatchResult("INVALID_VALUE")
        if not normalized:
            return MoodBatchResult("UNCHANGED")
        return self._song_tag_repo.replace_mood_tags_batch(normalized)

    @staticmethod
    def _normalize_mood_commands(
        commands: Sequence[MoodReplacementCommand],
    ) -> tuple[MoodReplacementCommand, ...]:
        """Validate a bounded mood-command sequence.

        Any repeated ``SongIdentity`` (even value-identical) raises ``ValueError``;
        ``replace_mood_tags_batch`` maps that to ``INVALID_VALUE`` with no mutation.
        Duplicates are never folded.

        Args:
            commands: The candidate bounded sequence of mood replacement commands.

        Returns:
            The validated commands in input order.

        Raises:
            TypeError: If ``commands`` is not a sequence or holds a non-command.
            ValueError: If the batch exceeds its bound or repeats a ``SongIdentity``.
        """
        if isinstance(commands, (str, bytes)) or not isinstance(commands, Sequence):
            raise TypeError("mood commands must be a sequence")
        if len(commands) > MOOD_WRITE_BATCH:
            raise ValueError("mood batch exceeds bound")
        seen: set[SongIdentity] = set()
        normalized: list[MoodReplacementCommand] = []
        for command in commands:
            if not isinstance(command, MoodReplacementCommand):
                raise TypeError("invalid mood command")
            if command.song in seen:
                raise ValueError("duplicate mood locator")
            seen.add(command.song)
            normalized.append(command)
        return tuple(normalized)

    def relink_tags(
        self,
        source: TagRef,
        target: TagRef,
        songs: Sequence[SongIdentity] | None = None,
    ) -> RelinkResult:
        """Remap song→tag edges from *source* to *target* (ADR-014 duplicate-safe).

        Source edges colliding with an existing target edge are dropped
        (``skipped``); the rest are re-pointed (``moved``). ``source_orphaned``
        reports whether the source tag lost all of its assignments. Returns a
        typed ``RelinkResult``; a source tag that does not exist yields
        ``RelinkResult(0, 0, 0)``.
        """
        source_ns = _ordinary_namespace(source.namespace)
        source_ids = self._tag_repo.get_tag_ids_by_identities(
            [{"namespace": source_ns, "name": source.name, "value": str(source.value)}]
        )
        source_key = (source_ns, source.name, str(source.value))
        source_id = source_ids.get(source_key)
        if source_id is None:
            return RelinkResult(moved=0, skipped=0, source_orphaned=0)
        target_ns = _ordinary_namespace(target.namespace)
        target_ids = self._tag_repo.get_or_create_tags_batch(
            [{"namespace": target_ns, "name": target.name, "value": str(target.value)}]
        )
        target_id = target_ids[(target_ns, target.name, str(target.value))]
        song_ids = self._resolve_song_ids(songs) if songs is not None else None
        counts = self._song_tag_repo.relink_song_tags(source_id, target_id, song_ids=song_ids)
        if counts["source_orphaned"]:
            # Orphan-tag invariant: a tag with no song assignment does not exist.
            self._tag_repo.delete_tag(source_id)
        return RelinkResult(
            moved=counts["moved"],
            skipped=counts["skipped"],
            source_orphaned=counts["source_orphaned"],
        )

    def remove_song_tags(
        self,
        song: SongIdentity,
        identities: Sequence[TagRef] | None = None,
    ) -> None:
        """Remove tag edges for one song and run a DB-wide orphaned-tag cleanup.

        ``identities`` is optional: when ``None`` all tag edges for the song are
        removed. Resolves the identities set-based without creating tags.

        Side effect: after every per-song removal a DB-wide
        ``cleanup_orphaned_tags()`` is run to preserve the orphan-tag invariant:
        tags that have lost their last song assignment are deleted. This behavior
        is intentional and unchanged.
        """
        song_id = self._resolve_song_id(song)
        if song_id is None:
            return
        if identities is None:
            self._song_tag_repo.replace_song_tags(song_id, [])
        else:
            tag_ids = self._tag_repo.get_tag_ids_by_identities(
                [
                    {"namespace": _ordinary_namespace(i.namespace), "name": i.name, "value": str(i.value)}
                    for i in identities
                ]
            )
            resolved = [
                tag_ids[(_ordinary_namespace(i.namespace), i.name, str(i.value))]
                for i in identities
                if (_ordinary_namespace(i.namespace), i.name, str(i.value)) in tag_ids
            ]
            if resolved:
                self._song_tag_repo.remove_tags_from_song(song_id, resolved)
        self._tag_repo.cleanup_orphaned_tags()

    def list_tag_value_frequencies(self, tag_names: list[str], limit: int) -> dict[str, list[tuple[str, int]]]:
        """Return value frequency distributions for the given tag names.

        The repository result is namespace-bearing; this facade reduces it to
        ``(value, count)`` pairs at its documented display boundary.
        """
        batch = self._tag_repo.get_tag_value_frequencies_batch(tag_names, limit=limit)
        return {name: [(value, count) for (_namespace, value, count) in pairs] for name, pairs in batch.items()}

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------

    def admin_cleanup_orphaned_tags(self) -> TagCleanupResult:
        """Delete orphaned tags (no song assignment) and report the outcome.

        Sole orphan-cleanup intent: only definitions with no song assignment are
        deleted, so a tag any song carries is never touched.
        """
        orphaned_ids = self._tag_repo.get_orphaned_tag_ids()
        deleted = self._tag_repo.delete_tags_by_ids(orphaned_ids) if orphaned_ids else 0
        return TagCleanupResult(deleted=deleted, orphaned=len(orphaned_ids))

    def delete_unused_tags(self, tags: Sequence[TagRef]) -> int:
        """Delete those of *tags* that no song carries (any more); returns how many.

        For an edit, which can only have left its own values unused: looking through every
        definition takes seconds on a large library.
        """
        ids = self._tag_repo.get_tag_ids_by_identities(
            [{"namespace": _ordinary_namespace(t.namespace), "name": t.name, "value": str(t.value)} for t in tags]
        )
        return self._tag_repo.delete_tags_by_ids(list(ids.values())) if ids else 0

    def count_unowned_namespace_tags(self, namespace: str, keep: Callable[[str], bool]) -> tuple[int, int]:
        """Preview: ``(assignments, songs)`` that ``remove_unowned_namespace_tags`` would touch."""
        return self._song_tag_repo.count_namespace_assignments_except(namespace, keep)

    def remove_unowned_namespace_tags(self, namespace: str, keep: Callable[[str], bool]) -> NomTagCleanResult:
        """Remove *namespace* tag assignments whose name *keep* does not accept and queue the files for rewrite.

        In one transaction: delete the assignments and move each affected song
        that was ``tags_current`` to ``tags_not_fresh``, so the next tag write
        rewrites its file (the writer clears the namespace first). Orphaned tag
        rows are then deleted.
        """
        try:
            deleted_for = self._song_tag_repo.remove_namespace_assignments_except(namespace, keep)
            song_ids = sorted(set(deleted_for))
            memberships = self._song_state_repo.get_song_states_for_songs(song_ids) if song_ids else {}
            current = [sid for sid in song_ids if STATE_TAGS_CURRENT in memberships.get(sid, set())]
            if current:
                # Commits the deletes together with the state move.
                self._song_state_repo.transition_state_for_songs(current, STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)
            else:
                self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        orphans = self.admin_cleanup_orphaned_tags()
        return NomTagCleanResult(
            removed_song_tags=len(deleted_for), changed_songs=len(song_ids), removed_tags=orphans.deleted
        )

    def admin_truncate_tags(self) -> None:
        """Remove all tag rows."""
        return self._tag_repo.truncate_tags()

    def admin_truncate_song_tag_assignments(self) -> None:
        """Remove all song-to-tag assignment edges."""
        return self._song_tag_repo.truncate_song_tag_assignments()
