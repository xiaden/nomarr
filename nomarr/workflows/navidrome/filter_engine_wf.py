"""Smart Playlist Filter Engine.

Executes parsed smart playlist filters using set operations.
This module sits in the workflows layer and orchestrates:
1. Calling simple persistence queries for each condition
2. Combining results using Python set operations (AND = intersection, OR = union)

Supports both:
- Full versioned tag keys (nom:happy_musicnn_mood_happy-msd-musicnn-1)
- File names (nom:happy, or its Navidrome field name nom_happy) which resolve to the
  versioned keys stored under them
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.navidrome.tag_query_comp import (
    find_files_matching_tag,
    resolve_field_to_storage_names,
)
from nomarr.helpers.dto.navidrome_dto import STANDARD_TAG_NAMES
from nomarr.helpers.tag_key_mapping import navidrome_field_name

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.navidrome_dto import SmartPlaylistFilter, TagCondition
    from nomarr.persistence.db import Database
else:
    # Need RuleGroup at runtime for recursive execution
    from nomarr.helpers.dto.navidrome_dto import RuleGroup


def _execute_rule_group(db: Database, rule_group: RuleGroup) -> set[SongIdentity]:  # type: ignore[name-defined]
    """Recursively execute a rule group and return matching song locators.

    Combines conditions and nested groups using set operations based on
    the group's logic (AND = intersection, OR = union).

    Args:
        db: Database instance
        rule_group: Rule group to execute (may contain nested groups)

    Returns:
        Set of semantic ``SongIdentity`` locators matching the rule group

    """
    result_sets: list[set[SongIdentity]] = []

    # Execute conditions in this group
    for condition in rule_group.conditions:
        file_ids = _execute_single_condition(db, condition)
        result_sets.append(file_ids)

    # Recursively execute nested groups
    for nested_group in rule_group.groups:
        file_ids = _execute_rule_group(db, nested_group)
        result_sets.append(file_ids)

    # Combine results based on logic
    if not result_sets:
        return set()  # Empty group

    if rule_group.logic == "AND":
        # All conditions/groups must match (intersection)
        return set.intersection(*result_sets)
    # logic == "OR"
    # Any condition/group can match (union)
    return set.union(*result_sets)


def execute_smart_playlist_filter(db: Database, playlist_filter: SmartPlaylistFilter) -> set[SongIdentity]:
    """Execute a smart playlist filter and return matching song locators.

    Uses Python set operations to combine conditions:
    - AND conditions: intersection of sets
    - OR conditions: union of sets
    Supports nested rule groups for complex boolean logic.

    Args:
        db: Database instance
        playlist_filter: Parsed smart playlist filter with nested groups

    Returns:
        Set of semantic ``SongIdentity`` locators matching the filter

    """
    return _execute_rule_group(db, playlist_filter.root)


def _resolve_tag_key(db: Database, tag_key: str) -> list[str]:
    """Resolve a tag key to actual storage key(s).

    Handles:
    - Standard tags (artist, album, year) - returned as-is
    - File names or Navidrome field names (nom:happy, nom_happy) - resolved to the
      versioned keys stored under them
    - Full versioned keys (nom:happy_musicnn_mood_happy-msd-musicnn-1) - returned with nom: prefix

    Args:
        db: Database instance
        tag_key: Tag key from user query

    Returns:
        List of storage keys to query (usually 1, several when a file name covers
        more than one versioned key)

    """
    # Strip any existing "nom:" prefix for lookup
    raw_key = tag_key.removeprefix("nom:")

    # Standard tags (artist, album, year, etc.) - no prefix needed
    if raw_key in STANDARD_TAG_NAMES:
        return [raw_key]

    nom_key = tag_key if tag_key.startswith(("nom:", "nom_", "nom-")) else f"nom:{tag_key}"
    storage_keys = resolve_field_to_storage_names(navidrome_field_name(nom_key), db)
    if storage_keys:
        logger.debug(f"[filter_engine] Resolved '{tag_key}' to {storage_keys}")
        return storage_keys

    # A full versioned key or an unknown name: query it as given, with the nom: prefix.
    return [tag_key if tag_key.startswith("nom:") else f"nom:{tag_key}"]


def _execute_single_condition(db: Database, condition: TagCondition) -> set[SongIdentity]:
    """Execute a single tag condition and return matching song locators.

    Supports both full versioned tag keys and short user-friendly names.
    Short names are resolved to actual storage keys before querying.

    Args:
        db: Database instance
        condition: Single tag condition

    Returns:
        Set of semantic ``SongIdentity`` locators matching the condition

    """
    # Resolve tag key to actual storage key(s)
    storage_keys = _resolve_tag_key(db, condition.tag_key)

    # Union results from all resolved keys
    all_matching: set[SongIdentity] = set()

    for name in storage_keys:
        if condition.operator == "contains":
            file_ids = find_files_matching_tag(
                db,
                name=name,
                operator="CONTAINS",
                value=str(condition.value),
            )
        elif condition.operator in {"notcontains", "!="}:
            # A song has several values, so "not" is the songs carrying the tag
            # minus the songs with a matching value; per-value negation would keep
            # a song for its other values.
            positive = "CONTAINS" if condition.operator == "notcontains" else "="
            value = str(condition.value) if condition.operator == "notcontains" else condition.value
            carriers = find_files_matching_tag(db, name=name, operator="CONTAINS", value="")
            file_ids = carriers - find_files_matching_tag(db, name=name, operator=positive, value=value)
        else:
            # Numeric comparison query
            file_ids = find_files_matching_tag(
                db,
                name=name,
                operator=condition.operator,
                value=condition.value,
            )
        all_matching.update(file_ids)

    return all_matching
