"""Tag query persistence wrappers for Navidrome workflows."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.components.tagging.tag_query_comp import get_file_ids_matching_tag
from nomarr.components.tagging.tag_stats_comp import get_unique_names
from nomarr.helpers.constants.file_tags import NOM_PREFIX
from nomarr.helpers.tag_key_mapping import navidrome_field_name

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database


def get_nomarr_tag_names(db: Database) -> list[str]:
    """Get all unique tag names used by Nomarr."""
    return get_unique_names(db, nomarr_only=True)


def find_files_matching_tag(
    db: Database,
    name: str,
    operator: str,
    value: Any,
) -> set[SongIdentity]:
    """Find song locators matching a tag condition.

    Returns UUID-bearing ``SongIdentity`` locators (never generated integer
    handles); the underlying analytics helper is the authoritative source.
    """
    return get_file_ids_matching_tag(db, name=name, operator=operator, value=value)


def get_field_to_storage_names(db: Database) -> dict[str, list[str]]:
    """Map each Navidrome field name to the database tag names stored under it.

    A field name is the file name of a tag (``nom_happy`` for ``nom:happy``), so one
    field can cover several versioned database keys.
    """
    names = load_file_tag_names(db)
    nom_names = [name for name in get_nomarr_tag_names(db) if name.startswith(NOM_PREFIX)]
    return {navidrome_field_name(file_name): db_names for file_name, db_names in names.group(nom_names).items()}


def resolve_field_to_storage_names(field_name: str, db: Database) -> list[str]:
    """Resolve a Navidrome field name to the database tag names stored under it."""
    return get_field_to_storage_names(db).get(field_name, [])
