"""Preview tag statistics workflow.

This workflow computes statistics for all tags in the library, useful for
debugging and understanding tag data before generating Navidrome config.

Stats include a short_name for user-friendly display in Navidrome UI.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.components.tagging.tag_stats_comp import get_all_tag_stats_batched
from nomarr.helpers.tag_key_mapping import is_head_score, navidrome_field_name

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def preview_tag_stats_workflow(db: Database) -> dict[str, dict[str, Any]]:
    """Preview statistics for all tags in the library.

    Returns stats for all tags: both standard tags (artist, album, year, etc.)
    and nomarr-namespaced tags (nom:mood-*, nom:effnet_*, etc.).

    Each tag stat includes:
    - type: string|number|integer
    - is_multivalue: bool
    - summary: string describing the tag values
    - total_count: number of files with this tag
    - short_name: the name a file carries for the tag (nom:happy for a versioned head key)
    - field_name: the Navidrome field name (nom_happy), as in the generated config

    Uses a batched database query for performance (single query instead of N queries).

    Args:
        db: Database instance

    Returns:
        Dict of tag_key -> stats dict

    """
    logger.info("[navidrome] Computing tag statistics (batched query)...")
    stats_by_tag = get_all_tag_stats_batched(db)

    # Add the file name and Navidrome field name to each tag's stats
    file_names = load_file_tag_names(db)
    for tag_key, stats in stats_by_tag.items():
        file_name = file_names.file_name(tag_key)
        stats["short_name"] = file_name
        stats["field_name"] = navidrome_field_name(file_name)
        stats["is_versioned"] = is_head_score(tag_key)

    logger.info(f"[navidrome] Completed {len(stats_by_tag)} tag summaries")
    return stats_by_tag
