"""What a tag write puts into a file: the song's ``nom:`` tags for the library's write mode, and the
curated standard fields the file no longer holds.

Shared by the tag-write job and the format converter, which writes the same tags into each new
file before it goes into place, so a converted song does not need a second write.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

from nomarr.components.tagging.standard_tags_comp import STANDARD_TAG_NAMES, standard_tag_changes
from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags, TagValue

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.helpers.dto.path_dto import LibraryPath

logger = logging.getLogger(__name__)

_READABLE_EXTENSIONS = frozenset({"mp3", "mp2", "aac", "m4a", "mp4", "m4p", "m4b", "flac", "ogg", "opus"})


def nom_tags(assignments: Sequence[SongTagAssignment]) -> Tags | None:
    """The song's ``nom`` namespace tags grouped by name; ``None`` when it has none."""
    grouped: dict[str, list[TagValue]] = {}
    for assignment in assignments:
        if assignment.namespace == "nom":
            # SongTagAssignment.value is typed ``object`` but is always a scalar
            # TagValue at runtime; the canonical ``Tag`` validates the type.
            grouped.setdefault(assignment.name, []).append(cast("TagValue", assignment.value))
    if not grouped:
        return None
    return Tags(items=tuple(Tag(name=name, values=tuple(values)) for name, values in grouped.items()))


def filter_tags_for_mode(db_tags: Tags | None, target_mode: str, has_calibration: bool) -> Tags | None:
    """Filter tags based on target mode and calibration state.

    Args:
        db_tags: All tags from database (Tags DTO), or ``None`` when no nomarr
            tags exist for the file.
        target_mode: "none", "minimal", or "full"
        has_calibration: Whether calibration exists

    Returns:
        Filtered ``Tags`` for file writing, or ``None`` when nothing should be
        written. ``None`` is the strict representation of "clear/remove all
        tags" — an empty ``Tags`` collection is invalid in the strict model,
        so the empty result is expressed as ``None`` instead.

    """
    # "none" mode clears the namespace entirely.
    if target_mode == "none":
        return None

    # No nomarr tags in DB -> nothing to write; clear to stay consistent.
    if db_tags is None:
        return None

    # Filter out mood tags if uncalibrated (applies to ALL modes)
    if not has_calibration:
        filtered_items = tuple(tag for tag in db_tags.items if not tag.name.startswith("mood-"))
    else:
        filtered_items = db_tags.items  # Already a tuple

    if target_mode == "minimal":
        # Only mood-tier tags
        filtered_items = tuple(tag for tag in filtered_items if tag.name.startswith("mood-"))

    if not filtered_items:
        return None

    # "full" mode - return all tags (already mood-filtered if uncalibrated)
    return Tags(items=filtered_items)


def standard_changes(assignments: Sequence[SongTagAssignment], library_path: LibraryPath) -> dict[str, list[str]]:
    """Standard fields to rewrite: database values that the file, read as Nomarr reads it, no longer holds.

    Formats the reader does not read have no database values to compare, so
    nothing is written to them. An unreadable file writes no standard fields
    (its Nomarr tags still go through the usual safe write).
    """
    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping

    if str(library_path.absolute).lower().rsplit(".", 1)[-1] not in _READABLE_EXTENSIONS:
        return {}
    db_values: dict[str, list[object]] = {}
    for assignment in assignments:
        if (assignment.namespace or "default") == "default" and assignment.name in STANDARD_TAG_NAMES:
            db_values.setdefault(assignment.name, []).append(assignment.value)
    try:
        file_values = extract_entity_tag_mapping(extract_metadata(library_path))
    except Exception as exc:  # any read failure (mutagen raises its own types) means "no standard writes"
        logger.warning("[write_file_tags] Could not read %s to compare standard tags: %s", library_path.relative, exc)
        return {}
    return standard_tag_changes(db_values, file_values)
