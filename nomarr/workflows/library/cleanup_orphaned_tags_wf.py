"""Tag cleanup workflow: delete tag definitions no song uses."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.tagging.tag_cleanup_comp import cleanup_orphaned_tags

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def cleanup_orphaned_tags_workflow(db: Database) -> dict[str, int]:
    """Delete every tag definition no song uses and report the counts.

    Safe by design: only definitions with no song assignment are deleted, so a tag
    any song still carries is never touched. There is no preview mode.

    Returns:
        ``orphaned_count`` (unused definitions found) and ``deleted_count``.
    """
    result = cleanup_orphaned_tags(db)
    log = logger.info if result.deleted else logger.debug
    log("[tag_cleanup] Deleted %d of %d orphaned tags", result.deleted, result.orphaned)
    return {"orphaned_count": result.orphaned, "deleted_count": result.deleted}
