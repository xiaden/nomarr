"""What a tag write puts into a file: the song's ``nom:`` tags for the library's write mode, and the
curated standard fields the file no longer holds.

Shared by the tag-write job and the format converter, which writes the same tags into each new
file before it goes into place, so a converted song does not need a second write. The conversion
note rides along in every write (``with_conversion_note``): it is bookkeeping, not a tag.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

from nomarr.components.tagging.standard_tags_comp import STANDARD_TAG_NAMES, standard_tag_changes
from nomarr.helpers.constants.audio_extensions import AUDIO_EXTENSIONS
from nomarr.helpers.constants.file_tags import CONVERSION_NOTE_NAME
from nomarr.helpers.dataclasses.song_tag_dataclass import MOOD_TIER_NAMES
from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags, TagValue

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.helpers.tag_key_mapping import FileTagNames

logger = logging.getLogger(__name__)


def nom_tags(assignments: Sequence[SongTagAssignment], names: FileTagNames) -> Tags | None:
    """The song's ``nom`` namespace tags grouped by the name a file carries; ``None`` when it has none.

    A head's score is named for its label (``nom:happy``), not its versioned database key;
    ``names`` decides each name. Tags whose file names coincide are merged into one tag.
    """
    grouped: dict[str, list[TagValue]] = {}
    for assignment in assignments:
        if assignment.namespace == "nom":
            # SongTagAssignment.value is typed ``object`` but is always a scalar
            # TagValue at runtime; the canonical ``Tag`` validates the type.
            grouped.setdefault(names.file_name(assignment.name), []).append(cast("TagValue", assignment.value))
    if not grouped:
        return None
    return Tags(items=tuple(Tag(name=name, values=tuple(values)) for name, values in grouped.items()))


def filter_tags_for_mode(
    assignments: Sequence[SongTagAssignment], names: FileTagNames, target_mode: str
) -> Tags | None:
    """The ``nom`` tags a file gets for *target_mode*, named as files carry them.

    Filtering is by database name, then ``nom_tags`` names what is left.

    Args:
        assignments: The song's tag assignments from the database.
        names: The database-name to file-name mapping.
        target_mode: ``"none"``, ``"minimal"`` or ``"full"``.

    Returns:
        The ``Tags`` to write, or ``None`` when nothing should be written. ``None`` is the
        strict representation of "clear all nomarr tags": an empty ``Tags`` is invalid.

    """
    if target_mode == "none":
        return None

    kept: list[SongTagAssignment] = []
    for assignment in assignments:
        if target_mode == "minimal" and assignment.name not in MOOD_TIER_NAMES:
            continue
        kept.append(assignment)
    return nom_tags(kept, names)


def with_conversion_note(tags: Tags | None, note: str | None) -> Tags | None:
    """*tags* with the file's conversion note added, whatever the write mode left of them.

    The writer clears the whole ``nom`` namespace first, so a note that is to stay in the file is part of
    every write, including one that otherwise writes no tags (``tags`` is ``None``).
    """
    if note is None:
        return tags
    items = (*(tags.items if tags is not None else ()), Tag(name=CONVERSION_NOTE_NAME, values=(note,)))
    return Tags(items=items)


def standard_changes(assignments: Sequence[SongTagAssignment], library_path: LibraryPath) -> dict[str, list[str]]:
    """Standard fields to rewrite: database values that the file, read as Nomarr reads it, no longer holds.

    Formats the reader does not read have no database values to compare, so
    nothing is written to them. An unreadable file writes no standard fields
    (its Nomarr tags still go through the usual safe write).
    """
    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping

    if library_path.absolute.suffix.lower() not in AUDIO_EXTENSIONS:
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
