"""Tag curation operations for TaggingFacade."""

from __future__ import annotations

from itertools import zip_longest
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_query_comp import locators_for_carriers
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.components.library.song_query_types import TrackSong
from nomarr.components.tagging.standard_tags_comp import STANDARD_TAG_NAMES
from nomarr.components.tagging.tag_query_comp import assignments_to_tags
from nomarr.components.tagging.tag_write_comp import relink_tag_edges, set_song_tags, set_song_tags_batch
from nomarr.helpers.constants.file_states import (
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.dto.tag_curation_dto import AddResult, MergeResult, RemoveResult, RenameResult, SplitResult
from nomarr.helpers.exceptions import TagNotFoundError
from nomarr.helpers.song_locator_codec import decode_song_locator

if TYPE_CHECKING:
    from collections.abc import Iterable

    from nomarr.persistence.db import Database

# Tag curation uses the public carrier-to-locator projection and semantic
# SongLocator values. Tag assignments use the public ``assignments_to_tags``
# projection; tag persistence remains owned by the tagging facade.


def _carrying(assignments: Iterable[SongTagAssignment], tag: TagRef) -> bool:
    """Whether the assignments include ``tag`` (same name, namespace and value text)."""
    return any(
        a.name == tag.name and (a.namespace or "default") == tag.namespace and str(a.value) == str(tag.value)
        for a in assignments
    )


_NOM_READ_ONLY = "Tags with 'nom:' prefix are read-only and cannot be edited"
_NOT_WRITTEN_TO_FILES = f"Only {', '.join(STANDARD_TAG_NAMES)} can be edited: other tags are not written into files"


_ARTIST_PAIR = {"artist": "artists", "artists": "artist"}


def _follow_edit(companion: list[str], old: list[str], new: list[str]) -> list[str]:
    """*companion* after a field changed from *old* to *new*.

    The values that left the field were renamed to the ones that came, in order; when
    more left than came, the rest were removed. Other values stay as they are.
    """
    left = [value for value in old if value not in new]
    came: list[str | None] = [value for value in new if value not in old]
    became = dict(zip_longest(left, came[: len(left)]))
    followed = (became.get(value, value) for value in companion)
    return list(dict.fromkeys(value for value in followed if value is not None))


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
            msg = "Unknown library for song locator"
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
    def _reject_unwritable(name: str) -> None:
        """Raise ValueError for a tag no edit may change: Nomarr's own (ADR-009), or one a tag write leaves out."""
        if name.startswith("nom:"):
            raise ValueError(_NOM_READ_ONLY)
        if name not in STANDARD_TAG_NAMES:
            raise ValueError(_NOT_WRITTEN_TO_FILES)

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
            msg = "Tag not found"
            raise TagNotFoundError(msg)
        return resolved

    def _relink_artists_twin(
        self,
        source_tag: TagRef,
        target_value: object,
        song_identities: list[SongIdentity] | None = None,
    ) -> None:
        """Carry an ``artist`` rename, merge or split over to the same value of ``artists``.

        Every song with an artist also carries ``artists``, and the tag write puts both
        into the file. Moving only ``artist`` would write the old name back as ARTISTS.
        """
        if source_tag.name != "artist" or source_tag.namespace != "default":
            return
        twin = TagRef(name="artists", value=source_tag.value, namespace="default")
        if self.db.library.get_tag(twin) is None:
            return
        twin_target = self.db.library.ensure_tag(TagRef(name="artists", value=target_value, namespace="default"))
        if song_identities is None:
            self._mark_matched_songs_write_pending(twin)
        relink_tag_edges(self.db, twin, twin_target, song_identities=song_identities)

    def rename_tag(self, source_tag: TagRef, new_value: str) -> RenameResult:
        """Rename a tag to a new value.

        Rejects nom: prefix tags (ADR-009). Creates target tag if needed,
        then relinks all edges from source to target.

        Args:
            source_tag: Complete natural identity of the source tag (``TagRef``).
                The interface decodes an opaque handle to ``TagRef`` before calling.
            new_value: New value for the tag

        Returns:
            RenameResult counts: ``added_tags`` (1 when the new value was a new tag),
            ``changed_song_tags`` (songs moved to it), ``removed_song_tags`` (songs
            that already carried the new value, so only lost the old one) and
            ``removed_tags`` (1 when the old value stopped existing).

        Raises:
            ValueError: If the tag is not found or cannot be edited

        """
        source_tag = self._get_tag_or_error(source_tag)
        self._reject_unwritable(source_tag.name)

        target_ref = TagRef(name=source_tag.name, value=new_value, namespace="default")
        creates_target = target_ref != source_tag and self.db.library.get_tag(target_ref) is None
        target_identity = self.db.library.ensure_tag(target_ref)

        # Queue the rewrite before relinking: a failure then leaves a harmless extra
        # pending write, never a moved song whose file is not rewritten.
        if target_ref != source_tag:
            self._mark_matched_songs_write_pending(source_tag)
        relink = relink_tag_edges(self.db, source_tag, target_identity)
        self._relink_artists_twin(source_tag, new_value)

        return RenameResult(
            added_tags=int(creates_target),
            changed_song_tags=relink.moved,
            removed_song_tags=relink.skipped,
            removed_tags=int(relink.source_orphaned),
        )

    def merge_tags(self, source_tags: list[TagRef], canonical_tag: TagRef) -> MergeResult:
        """Merge multiple source tags into a canonical tag.

        Rejects nom: prefix tags (ADR-009). Iterates each source through
        relink_tag_edges to the canonical target.

        Args:
            source_tags: Complete natural identities of the tags to merge FROM.
            canonical_tag: Complete natural identity of the tag to merge INTO.

        Returns:
            MergeResult counts: ``changed_song_tags`` (songs moved to the canonical
            tag), ``removed_song_tags`` (songs that already carried it) and
            ``removed_tags`` (source values that stopped existing).

        Raises:
            ValueError: If any tag not found or has nom: prefix

        """
        canonical_tag = self._get_tag_or_error(canonical_tag)
        self._reject_unwritable(canonical_tag.name)

        changed_song_tags = 0
        removed_song_tags = 0
        removed_tags = 0

        # Check every source before moving any: a refused merge changes nothing.
        sources = [self._get_tag_or_error(tag) for tag in source_tags if tag != canonical_tag]
        for source_tag in sources:
            self._reject_unwritable(source_tag.name)

        for source_tag in sources:
            self._mark_matched_songs_write_pending(source_tag)
            relink = relink_tag_edges(self.db, source_tag, canonical_tag)
            self._relink_artists_twin(source_tag, canonical_tag.value)
            changed_song_tags += relink.moved
            removed_song_tags += relink.skipped
            removed_tags += int(relink.source_orphaned)

        return MergeResult(
            changed_song_tags=changed_song_tags,
            removed_song_tags=removed_song_tags,
            removed_tags=removed_tags,
        )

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
            SplitResult counts: ``added_tags``, ``changed_song_tags``,
            ``removed_song_tags``, ``removed_tags`` as for a rename, plus
            ``missing_songs`` (requested songs not in the library) and
            ``missing_song_tags`` (requested songs that do not carry the source value).

        Raises:
            ValueError: If tag not found, has nom: prefix, or a token names an
                unknown library.

        """
        source_tag = self._get_tag_or_error(source_tag)
        self._reject_unwritable(source_tag.name)

        # Resolve every song before creating anything: a refused split changes nothing.
        song_identities = list(dict.fromkeys(self._song_identity_from_token(token) for token in song_ids))
        current = self.db.library.list_song_tags_for_songs(song_identities, name_starts_with=source_tag.name)
        missing_songs = sum(1 for song in song_identities if song not in current)
        missing_song_tags = sum(1 for song, assigned in current.items() if not _carrying(assigned, source_tag))

        target_ref = TagRef(name=source_tag.name, value=new_value, namespace="default")
        creates_target = target_ref != source_tag and self.db.library.get_tag(target_ref) is None
        target_identity = self.db.library.ensure_tag(target_ref)

        if target_ref != source_tag:
            self._mark_songs_write_pending(
                [song for song, assigned in current.items() if _carrying(assigned, source_tag)]
            )
        relink = relink_tag_edges(
            self.db,
            source_tag,
            target_identity,
            song_identities=song_identities,
        )
        self._relink_artists_twin(source_tag, new_value, song_identities)

        return SplitResult(
            added_tags=int(creates_target),
            changed_song_tags=relink.moved,
            removed_song_tags=relink.skipped,
            removed_tags=int(relink.source_orphaned),
            missing_songs=missing_songs,
            missing_song_tags=missing_song_tags,
        )

    def remove_tag(self, tag: TagRef, song_ids: list[str] | None = None) -> RemoveResult:
        """Take a tag value off songs, leaving their other values of that tag.

        ``song_ids`` (opaque ``nom1`` tokens) limits it to those songs; ``None``
        takes it off every song, so the value stops existing. Songs are marked
        for writing, like any curation edit. Rejects nom: tags (ADR-009).
        """
        tag = self._get_tag_or_error(tag)
        self._reject_unwritable(tag.name)
        if song_ids is None:
            carriers = [
                TrackSong(song=s, metadata={}, isrc=None) for s in self.db.library.find_songs_with_tag(tag, limit=None)
            ]
            songs = [locator for locator in locators_for_carriers(self.db, carriers) if locator is not None]
        else:
            songs = [self._song_identity_from_token(token) for token in song_ids]
        songs = list(dict.fromkeys(songs))
        current = self.db.library.list_song_tags_for_songs(songs, name_starts_with=tag.name)
        missing_songs = 0
        missing_song_tags = 0
        removed: list[SongIdentity] = []
        entries: list[dict[str, Any]] = []
        for song in songs:
            if song not in current:
                missing_songs += 1
                continue
            assignments = [
                a for a in current[song] if a.name == tag.name and (a.namespace or "default") == tag.namespace
            ]
            if not _carrying(assignments, tag):
                missing_song_tags += 1
                continue
            remaining = [a.value for a in assignments if str(a.value) != str(tag.value)]
            entries.append({"song": song, "name": tag.name, "values": remaining})
            if tag.name == "artist" and tag.namespace == "default":
                # The same artist leaves the song's ``artists`` too, or the file keeps writing it back.
                others = [
                    a.value
                    for a in current[song]
                    if a.name == "artists"
                    and (a.namespace or "default") == "default"
                    and str(a.value) != str(tag.value)
                ]
                entries.append({"song": song, "name": "artists", "values": others})
            removed.append(song)
        # Queue the rewrite first: a failure then leaves a harmless extra pending write,
        # never a changed tag whose file is not rewritten.
        self._mark_songs_write_pending(removed)
        set_song_tags_batch(self.db, entries)
        # The value is gone from songs that carried it last (orphan-tag invariant).
        touched = [tag]
        if tag.name == "artist" and tag.namespace == "default":
            touched.append(TagRef(name="artists", value=tag.value))
        return RemoveResult(
            removed_song_tags=len(removed),
            removed_tags=self.db.library.delete_unused_tags(touched),
            missing_songs=missing_songs,
            missing_song_tags=missing_song_tags,
        )

    def add_tag(self, tag: TagRef, song_ids: list[str]) -> AddResult:
        """Give songs a tag value, keeping their other values of that tag.

        ``song_ids`` are opaque ``nom1`` tokens. Songs that already carry the
        value are counted as unchanged (left alone); tokens naming songs not in the
        library are counted as missing. Changed songs are marked for writing,
        like any curation edit. Rejects nom: tags (ADR-009).
        """
        self._reject_unwritable(tag.name)
        songs = list(dict.fromkeys(self._song_identity_from_token(token) for token in song_ids))
        current = self.db.library.list_song_tags_for_songs(songs, name_starts_with=tag.name)
        creates_tag = self.db.library.get_tag(tag) is None
        missing_songs = 0
        unchanged_song_tags = 0
        added: list[SongIdentity] = []
        entries: list[dict[str, Any]] = []
        for song in songs:
            if song not in current:
                missing_songs += 1
                continue
            values = [
                a.value for a in current[song] if a.name == tag.name and (a.namespace or "default") == tag.namespace
            ]
            if any(str(value) == str(tag.value) for value in values):
                unchanged_song_tags += 1
                continue
            entries.append({"song": song, "name": tag.name, "values": [*values, tag.value]})
            added.append(song)
        self._mark_songs_write_pending(added)
        set_song_tags_batch(self.db, entries)
        return AddResult(
            added_song_tags=len(added),
            added_tags=int(creates_tag and bool(added)),
            unchanged_song_tags=unchanged_song_tags,
            missing_songs=missing_songs,
        )

    def update_song_tags(self, song_id: str, name: str, values: list[str], *, keep_other: bool = False) -> dict:
        """Update the value of a single tag on a song.

        A renamed or removed ``artist`` value is renamed or removed in ``artists``
        too, and the other way round, so the next read cannot bring it back.

        Args:
            song_id: Opaque ``nom1`` SongLocator token for the target song.
            name: The tag name to update.
            values: The new values to assign.
            keep_other: The same save also sets the other of ``artist`` and
                ``artists``, so that one is stored as typed and nothing follows.

        Returns:
            An API wire-shaped dict with ``file_id``, ``name``, ``tags`` and the
            counts ``added_song_tags``, ``removed_song_tags``, ``added_tags`` (values
            no song carried before) and ``removed_tags`` (values no song carries now) and ``missing_songs`` (1 when the
            song is not in the library, in which case nothing is written).
            The ``file_id`` value is the same opaque ``nom1`` token supplied in
            ``song_id``; it is a wire field name, not an integer identity.
        """
        self._reject_unwritable(name)
        song = self._song_identity_from_token(song_id)
        other = None if keep_other else _ARTIST_PAIR.get(name)
        prefix = "artist" if other else name
        known = self.db.library.list_song_tags_for_songs([song], name_starts_with=prefix)
        if song not in known:
            return {
                "file_id": song_id,
                "name": name,
                "tags": [],
                "added_song_tags": 0,
                "removed_song_tags": 0,
                "added_tags": 0,
                "removed_tags": 0,
                "missing_songs": 1,
            }
        stored = [(a.namespace or "default", str(a.value)) for a in known[song] if a.name == name]
        wanted = list(dict.fromkeys(("default", str(value)) for value in values))
        before, after = set(stored), set(wanted)
        added_tags = sum(
            1
            for namespace, value in after - before
            if self.db.library.get_tag(TagRef(name=name, value=value, namespace=namespace)) is None
        )
        companion = [str(a.value) for a in known[song] if a.name == other and (a.namespace or "default") == "default"]
        followed = _follow_edit(companion, [value for _, value in stored], [value for _, value in wanted])
        dropped = set(companion) - set(followed)
        # A new order of the same values is a change too: the file keeps them in order.
        if stored != wanted:
            # Queue the rewrite first (see remove_tag); an unchanged save leaves the file alone.
            self._mark_song_write_pending(song)
            if followed == companion:
                set_song_tags(self.db, song, name, list(values))
            else:
                set_song_tags_batch(
                    self.db,
                    [
                        {"song": song, "name": name, "values": list(values)},
                        {"song": song, "name": other, "values": followed},
                    ],
                )
        # Values this edit took off the song's last carrier stop existing (orphan-tag invariant).
        removed_tags = self.db.library.delete_unused_tags(
            [TagRef(name=name, value=value, namespace=namespace) for namespace, value in sorted(before - after)]
            + [TagRef(name=other, value=value, namespace="default") for value in sorted(dropped) if other]
        )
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
            "added_song_tags": len(after - before),
            "removed_song_tags": len(before - after),
            "added_tags": added_tags,
            "removed_tags": removed_tags,
            "missing_songs": 0,
        }
