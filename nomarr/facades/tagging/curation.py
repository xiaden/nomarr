"""Tag curation operations for TaggingFacade."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_query_comp import locators_for_carriers
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.components.library.song_query_types import TrackSong
from nomarr.components.tagging.tag_query_comp import assignments_to_tags
from nomarr.components.tagging.tag_write_comp import relink_tag_edges, set_song_tags, set_song_tags_batch
from nomarr.helpers.constants.file_states import (
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dto.tag_curation_dto import AddResult, MergeResult, RemoveResult, RenameResult, SplitResult
from nomarr.helpers.song_locator_codec import decode_song_locator

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

# Tag curation uses the public carrier-to-locator projection and semantic
# SongLocator values. Tag assignments use the public ``assignments_to_tags``
# projection; tag persistence remains owned by the tagging facade.


class TaggingCurationMixin:
    """Mixin providing tag curation methods."""

    db: Database

    def _mark_song_write_pending(self, song: SongIdentity) -> None:
        """Queue a curated song for both projection and file write-back."""
        self._mark_songs_write_pending([song])

    def _mark_songs_write_pending(self, songs: list[SongIdentity]) -> None:
        """Queue curated songs for projection and file write-back, in batches rather than per song."""
        songs = list(dict.fromkeys(songs))
        if not songs:
            return
        transition_song_state(self.db, songs, STATE_WRITTEN, STATE_NOT_WRITTEN)
        memberships = self.db.app.song_state_memberships(songs)
        current = [song for song in songs if STATE_TAGS_CURRENT in memberships.get(song, set())]
        if current:
            transition_song_state(self.db, current, STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)

    def _song_identity_from_token(self, token: str) -> SongIdentity:
        """Resolve one opaque ``nom1`` SongLocator token to its semantic locator.

        The wire boundary owns the token format; the service resolves the decoded
        ``library_uuid`` to the owning library through the canonical facade and
        builds the request-scoped ``SongIdentity``. No generated integer identity
        and no integer identity bridge participates. An unknown library
        is a deterministic not-found ``ValueError``.
        """
        payload = decode_song_locator(token)
        library = self.db.library.get_library_by_uuid(payload.library_uuid)
        if library is None:
            msg = f"Unknown library for song locator: {payload.library_uuid}"
            raise ValueError(msg)
        return SongIdentity(
            library=LibraryIdentity(
                library_uuid=payload.library_uuid,
                name=library.name,
                root_path=library.root_path,
            ),
            normalized_path=payload.path,
        )

    def _mark_matched_songs_write_pending(self, tag: TagRef) -> None:
        """Mark every located song carrying ``tag`` as write-pending.

        ``find_songs_with_tag`` returns bare semantic songs without their owning
        library; each song is wrapped in the public ``TrackSong`` carrier and
        projected through the shared read boundary. Unresolved (stale) songs are
        skipped rather than re-addressed by guesswork.
        """
        songs = list(self.db.library.find_songs_with_tag(tag, limit=None))
        carriers = [TrackSong(song=song, metadata={}, isrc=None) for song in songs]
        self._mark_songs_write_pending(
            [locator for locator in locators_for_carriers(self.db, carriers) if locator is not None]
        )

    @staticmethod
    def _reject_nom_prefix(name: str | None = None, *, identity: TagRef | None = None) -> None:
        """Raise ValueError if the tag or name has the read-only nom: prefix (ADR-009)."""
        if name is not None and name.startswith("nom:"):
            msg = f"Tags with 'nom:' prefix are read-only and cannot be edited: name={name}"
            raise ValueError(msg)
        if identity is not None and identity.name.startswith("nom:"):
            msg = f"Tags with 'nom:' prefix are read-only and cannot be edited: {identity.name}={identity.value}"
            raise ValueError(msg)

    def _get_tag_or_error(self, identity: TagRef) -> TagRef:
        """Resolve a complete natural tag identity via the facade, or raise ValueError.

        The interface boundary owns decoding an opaque handle to ``TagRef`` before
        this service is called, so ``identity`` is already the complete natural
        (name, value, namespace) key. This helper verifies that natural tag still
        exists in the database through ``db.library.get_tag`` -- never a storage
        primary key, never ``int()`` conversion, never the root tag bridge. A
        missing natural identity is a deterministic not-found ``ValueError`` that
        the interface maps to its existing 400/404 policy.
        """
        resolved = self.db.library.get_tag(identity)
        if resolved is None:
            msg = f"Tag not found: {identity.name}={identity.value}"
            raise ValueError(msg)
        return resolved

    def rename_tag(self, source_tag: TagRef, new_value: str) -> RenameResult:
        """Rename a tag to a new value.

        Rejects nom: prefix tags (ADR-009). Creates target tag if needed,
        then relinks all edges from source to target.

        Args:
            source_tag: Complete natural identity of the source tag (``TagRef``).
                The interface decodes an opaque handle to ``TagRef`` before calling.
            new_value: New value for the tag

        Returns:
            RenameResult with moved count and whether it merged into existing

        Raises:
            ValueError: If tag not found or has nom: prefix

        """
        source_tag = self._get_tag_or_error(source_tag)
        self._reject_nom_prefix(identity=source_tag)

        target_ref = TagRef(name=source_tag.name, value=new_value, namespace="default")
        merged_into_existing = target_ref != source_tag and self.db.library.get_tag(target_ref) is not None
        target_identity = self.db.library.ensure_tag(target_ref)

        # Queue the rewrite before relinking: a failure then leaves a harmless extra
        # pending write, never a moved song whose file is not rewritten.
        self._mark_matched_songs_write_pending(source_tag)
        relink = relink_tag_edges(self.db, source_tag, target_identity)

        return RenameResult(moved=relink.moved, merged_into_existing=merged_into_existing)

    def merge_tags(self, source_tags: list[TagRef], canonical_tag: TagRef) -> MergeResult:
        """Merge multiple source tags into a canonical tag.

        Rejects nom: prefix tags (ADR-009). Iterates each source through
        relink_tag_edges to the canonical target.

        Args:
            source_tags: Complete natural identities of the tags to merge FROM.
            canonical_tag: Complete natural identity of the tag to merge INTO.

        Returns:
            MergeResult with total_moved and sources_removed counts

        Raises:
            ValueError: If any tag not found or has nom: prefix

        """
        canonical_tag = self._get_tag_or_error(canonical_tag)
        self._reject_nom_prefix(identity=canonical_tag)

        total_moved = 0
        sources_removed = 0

        # Check every source before moving any: a refused merge changes nothing.
        sources = [self._get_tag_or_error(tag) for tag in source_tags if tag != canonical_tag]
        for source_tag in sources:
            self._reject_nom_prefix(identity=source_tag)

        for source_tag in sources:
            self._mark_matched_songs_write_pending(source_tag)
            relink = relink_tag_edges(self.db, source_tag, canonical_tag)
            total_moved += relink.moved
            if relink.source_orphaned:
                sources_removed += 1

        return MergeResult(total_moved=total_moved, sources_removed=sources_removed)

    def split_tag(self, source_tag: TagRef, song_ids: list[str], new_value: str) -> SplitResult:
        """Split selected songs from a tag into a new tag value.

        Rejects nom: prefix tags (ADR-009). Creates a new tag with the given
        value and relinks only the specified songs.

        Args:
            source_tag: Complete natural identity of the source tag to split FROM.
                The interface decodes an opaque handle to ``TagRef`` before calling.
            song_ids: Opaque ``nom1`` SongLocator tokens naming the songs to move
                to the new tag. Each token is decoded via
                ``_song_identity_from_token`` to a semantic ``SongIdentity``;
                there is no integer/resolver reinterpretation and no fallback.
            new_value: Value for the new tag

        Returns:
            SplitResult with moved count and whether a new tag was created

        Raises:
            ValueError: If tag not found, has nom: prefix, or a token names an
                unknown library.

        """
        source_tag = self._get_tag_or_error(source_tag)
        self._reject_nom_prefix(identity=source_tag)

        # Resolve every song before creating anything: a refused split changes nothing.
        song_identities = [self._song_identity_from_token(token) for token in song_ids]

        target_ref = TagRef(name=source_tag.name, value=new_value, namespace="default")
        new_tag_created = target_ref != source_tag and self.db.library.get_tag(target_ref) is None
        target_identity = self.db.library.ensure_tag(target_ref)

        self._mark_songs_write_pending(song_identities)
        relink = relink_tag_edges(
            self.db,
            source_tag,
            target_identity,
            song_identities=song_identities,
        )

        return SplitResult(moved=relink.moved, new_tag_created=new_tag_created)

    def remove_tag(self, tag: TagRef, song_ids: list[str] | None = None) -> RemoveResult:
        """Take a tag value off songs, leaving their other values of that tag.

        ``song_ids`` (opaque ``nom1`` tokens) limits it to those songs; ``None``
        takes it off every song, so the value stops existing. Songs are marked
        for writing, like any curation edit. Rejects nom: tags (ADR-009).
        """
        tag = self._get_tag_or_error(tag)
        self._reject_nom_prefix(identity=tag)
        if song_ids is None:
            carriers = [
                TrackSong(song=s, metadata={}, isrc=None) for s in self.db.library.find_songs_with_tag(tag, limit=None)
            ]
            songs = [locator for locator in locators_for_carriers(self.db, carriers) if locator is not None]
        else:
            songs = [self._song_identity_from_token(token) for token in song_ids]
        current = self.db.library.list_song_tags_for_songs(songs, name_starts_with=tag.name)
        removed: list[SongIdentity] = []
        entries: list[dict[str, Any]] = []
        for song in songs:
            assignments = [
                a for a in current.get(song, ()) if a.name == tag.name and (a.namespace or "default") == tag.namespace
            ]
            if not any(str(a.value) == str(tag.value) for a in assignments):
                continue
            remaining = [a.value for a in assignments if str(a.value) != str(tag.value)]
            entries.append({"song": song, "name": tag.name, "values": remaining})
            removed.append(song)
        set_song_tags_batch(self.db, entries)
        # The value is gone from songs that carried it last (orphan-tag invariant).
        self.db.library.admin_cleanup_orphaned_tags()
        self._mark_songs_write_pending(removed)
        return RemoveResult(removed_from=len(removed))

    def add_tag(self, tag: TagRef, song_ids: list[str]) -> AddResult:
        """Give songs a tag value, keeping their other values of that tag.

        ``song_ids`` are opaque ``nom1`` tokens. Songs that already carry the
        value are left alone. Changed songs are marked for writing, like any
        curation edit. Rejects nom: tags (ADR-009).
        """
        self._reject_nom_prefix(identity=tag)
        songs = [self._song_identity_from_token(token) for token in song_ids]
        current = self.db.library.list_song_tags_for_songs(songs, name_starts_with=tag.name)
        added: list[SongIdentity] = []
        entries: list[dict[str, Any]] = []
        for song in songs:
            values = [
                a.value
                for a in current.get(song, ())
                if a.name == tag.name and (a.namespace or "default") == tag.namespace
            ]
            if any(str(value) == str(tag.value) for value in values):
                continue
            entries.append({"song": song, "name": tag.name, "values": [*values, tag.value]})
            added.append(song)
        set_song_tags_batch(self.db, entries)
        self._mark_songs_write_pending(added)
        return AddResult(added_to=len(added))

    def update_song_tags(self, song_id: str, name: str, values: list[str]) -> dict:
        """Update the value of a single tag on a song.

        Args:
            song_id: Opaque ``nom1`` SongLocator token for the target song.
            name: The tag name to update.
            values: The new values to assign.

        Returns:
            An API wire-shaped dict with ``file_id``, ``name``, and ``tags``.
            The ``file_id`` value is the same opaque ``nom1`` token supplied in
            ``song_id``; it is a wire field name, not an integer identity.
        """
        self._reject_nom_prefix(name=name)
        song = self._song_identity_from_token(song_id)
        set_song_tags(self.db, song, name, list(values))
        # Values this edit took off the song's last carrier stop existing (orphan-tag invariant).
        self.db.library.admin_cleanup_orphaned_tags()
        self._mark_song_write_pending(song)
        assignments = self.db.library.list_tags_for_song(song)
        matching = [assignment for assignment in assignments if assignment.name == name]
        tags = assignments_to_tags(matching) if matching else None
        if tags is None:
            tags_list: list[dict[str, Any]] = []
        else:
            tags_list = [
                {
                    "key": tag.name,
                    "value": str(value),
                    "tag_type": "string",
                    "is_nomarr": tag.name.startswith("nom:"),
                }
                for tag in tags
                for value in tag.values
            ]
        return {
            "file_id": song_id,
            "name": name,
            "tags": tags_list,
        }
