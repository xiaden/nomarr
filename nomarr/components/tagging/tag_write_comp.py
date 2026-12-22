"""Tag write and curation helpers extracted from legacy tag persistence.

All writes route through the sealed tag facade (``LibraryTagsDb``) using
domain identities (``SongIdentity`` / ``TagRef``) and typed assignment
commands (``SongTagAssignment``). Song operations accept semantic locators
without crossing an integer identity bridge; tag relink uses the facade
``relink_tags`` intent
and consumes the typed ``RelinkResult``. No integer tag resolution, raw
replacement dictionaries, edge scans, or manual collision/orphan bookkeeping
remains at this layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import RelinkResult, SongTagAssignment, TagRef

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.tags_dataclass import TagValue
    from nomarr.persistence.db import Database


def _merge_replaced_assignments(
    existing_tags: Sequence[SongTagAssignment],
    *,
    replacements_by_name: dict[str, list[TagValue]],
    namespace: str = "default",
) -> list[SongTagAssignment]:
    """Merge existing assignments, replacing every value for the given names (new ones live in *namespace*)."""
    replaced_names = set(replacements_by_name)
    merged_tags = [assignment for assignment in existing_tags if assignment.name not in replaced_names]
    for name, values in replacements_by_name.items():
        merged_tags.extend(
            SongTagAssignment(name=name, value=value, namespace=namespace) for value in dict.fromkeys(values)
        )
    return merged_tags


def set_song_tags(db: Database, song: SongIdentity, name: str, values: list[TagValue]) -> None:
    """Replace all tags for one natural song locator and name pair."""
    existing_tags = db.library.list_tags_for_song(song)
    db.library.replace_song_tags(
        song,
        _merge_replaced_assignments(existing_tags, replacements_by_name={name: values}),
    )


def _validate_tag_value(value: object) -> TagValue:
    """Runtime validation that a value is an acceptable tag value type."""
    if isinstance(value, str | int | float | bool):
        return value
    raise TypeError(f"Invalid tag value type: {type(value).__name__}")


def set_song_tags_batch(db: Database, entries: list[dict[str, Any]]) -> None:
    """Replace tags for many natural song locators and name pairs.

    An entry's optional ``namespace`` (default ``"default"``) is the namespace its values are
    stored in; all entries of one song share one.
    """
    if not entries:
        return

    replacements_by_song: dict[SongIdentity, dict[str, list[TagValue]]] = {}
    namespace_by_song: dict[SongIdentity, str] = {}
    for entry in entries:
        song = entry["song"]
        if not isinstance(song, SongIdentity):
            raise TypeError("song entry must be a SongIdentity")
        name = str(entry["name"])
        values = [_validate_tag_value(value) for value in entry["values"]]
        song_replacements = replacements_by_song.setdefault(song, {})
        namespace = str(entry.get("namespace", "default"))
        if namespace_by_song.setdefault(song, namespace) != namespace:
            raise ValueError("entries of one song must share a namespace")
        song_replacements.setdefault(name, []).extend(values)

    existing_tags_by_song = db.library.list_song_tags_for_songs(list(replacements_by_song))
    for song, replacements_by_name in replacements_by_song.items():
        db.library.replace_song_tags(
            song,
            _merge_replaced_assignments(
                existing_tags_by_song.get(song, ()),
                replacements_by_name=replacements_by_name,
                namespace=namespace_by_song[song],
            ),
        )


def add_song_tag(db: Database, song: SongIdentity, name: str, value: TagValue) -> None:
    """Add one tag value to a song without replacing other values for the name."""
    existing_tags = db.library.list_tags_for_song(song)
    db.library.replace_song_tags(
        song,
        [*existing_tags, SongTagAssignment(name=name, value=value)],
    )


def delete_song_tags(db: Database, song: SongIdentity) -> None:
    """Delete all tag edges for one song."""
    db.library.remove_song_tags(song)


def relink_tag_edges(
    db: Database,
    source: TagRef,
    target: TagRef,
    song_identities: Sequence[SongIdentity] | None = None,
) -> RelinkResult:
    """Relink source edges to target via the sealed duplicate-safe relink intent.

    Returns the facade's typed ``RelinkResult``. A no-op source==target or a
    source tag that does not exist yields ``RelinkResult(0, 0, 0)``.
    """
    if source == target:
        return RelinkResult(moved=0, skipped=0, source_orphaned=0)
    return db.library.relink_tags(source, target, songs=song_identities)
