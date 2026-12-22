"""Navidrome configuration generation workflow.

Generates navidrome.toml custom tag configuration from tags data.
Field names and aliases are the names files carry: a head's score is ``nom:{label}``
(the backbone is appended only for a label two registered heads share).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.navidrome.tag_query_comp import get_nomarr_tag_names
from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.helpers.constants.file_tags import ITUNES_FREEFORM_PREFIX, NAVIDROME_FLOAT_TYPE
from nomarr.helpers.tag_key_mapping import is_head_score, navidrome_field_name, vorbis_key

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.persistence.db import Database


def generate_navidrome_config_workflow(db: Database) -> str:
    """Generate Navidrome TOML configuration for custom tags.

    Queries the tags table to discover all nomarr tags, detects their types,
    and generates proper TOML configuration with user-friendly field names.

    Each file name is listed once, as a field name (e.g., nom_happy) with its three
    format aliases (ID3, iTunes, Vorbis). Head scores are numeric (``Type = "float"``).

    Args:
        db: Database instance

    Returns:
        TOML configuration string ready to paste into navidrome.toml

    USAGE:
        >>> from nomarr.persistence.db import Database
        >>> from nomarr.workflows.navidrome.generate_navidrome_config_wf import generate_navidrome_config_workflow
        >>> db = Database("/path/to/library.db")
        >>> toml_config = generate_navidrome_config_workflow(db=db)
        >>> print(toml_config)

    """
    logger.info("[navidrome] Generating Navidrome config from library tags")
    all_names = get_nomarr_tag_names(db)
    if not all_names:
        return "# No tags found in library. Run a library scan first.\n"
    filtered_names = [name for name in all_names if name.startswith("nom:")]
    if not filtered_names:
        return "# No tags found with 'nom:' prefix. Check your tag namespace setting.\n"
    logger.info(f"[navidrome] Found {len(filtered_names)} tags with 'nom:' prefix")

    config_lines = [
        "# Navidrome Custom Tags Configuration",
        f"# Generated from library with {len(filtered_names)} tags",
        "#",
        "# Add this to your navidrome.toml file, then run a FULL scan (not quick scan)",
        "#",
        "# Field names and aliases are the names the files carry (nom:happy, NOM_HAPPY).",
        "",
    ]

    # Distinct values and song assignments per tag name, in one query.
    summaries = db.library.list_tag_name_summaries(name_prefix="nom:")

    # One entry per file name: several versioned database keys can share one.
    names_by_file_name = load_file_tag_names(db).group(filtered_names)

    for file_name in sorted(names_by_file_name):
        names = names_by_file_name[file_name]
        field_name = navidrome_field_name(file_name)

        total_count = 0
        tag_type = NAVIDROME_FLOAT_TYPE if any(is_head_score(name) for name in names) else "string"
        is_multivalue = False
        for name in names:
            stats = _compute_tag_stats(*summaries.get(name, (0, 0)))
            total_count += stats["total_count"]
            if stats["is_multivalue"]:
                is_multivalue = True

        aliases_json = _format_aliases_json(_generate_alias_list(file_name))

        config_lines.append(f"# {file_name} ({total_count} files)")
        if names != [file_name]:
            config_lines.append(f"#   Stored as: {', '.join(names)}")

        config_lines.append(f"Tags.{field_name}.Aliases = {aliases_json}")
        if tag_type != "string":
            config_lines.append(f'Tags.{field_name}.Type = "{tag_type}"')
        elif is_multivalue:
            config_lines.append(f'Tags.{field_name}.Split = ["; "]')
        config_lines.append("")

    config_lines.append("# End of generated configuration")
    return "\n".join(config_lines)


def _compute_tag_stats(distinct_values: int, songs: int) -> dict[str, Any]:
    """Compute tag statistics from a name's distinct values and song assignments.

    Tag values are stored and returned as text, so the statistics call every tag a ``string``;
    the config types head scores as numbers from their names.
    """
    return {"type": "string", "is_multivalue": distinct_values > 1, "total_count": songs}


def _generate_alias_list(file_name: str) -> list[str]:
    """The three tag format aliases for a file name.

    Args:
        file_name: The name a file carries (e.g., "nom:happy")

    Returns:
        List of three aliases: [ID3, iTunes, Vorbis]

    """
    return [file_name, f"{ITUNES_FREEFORM_PREFIX}{file_name}", vorbis_key(file_name)]


def _format_aliases_json(aliases: list[str]) -> str:
    """Format aliases list as JSON array for TOML."""
    escaped = [f'"{a}"' for a in aliases]
    return f"[{', '.join(escaped)}]"
