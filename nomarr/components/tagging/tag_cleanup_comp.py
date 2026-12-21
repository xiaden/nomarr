"""Tag cleanup helper.

Delegates orphan-tag discovery and deletion to the sealed tag facade
(``db.library.admin_cleanup_orphaned_tags``, returning the typed
``TagCleanupResult``). No integer tag-id bookkeeping or raw edge scans remain at
this layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_tag_dataclass import TagCleanupResult
    from nomarr.persistence.db import Database


def cleanup_orphaned_tags(db: Database) -> TagCleanupResult:
    """Delete orphaned tags (no song assignment) and return the typed domain result."""
    return db.library.admin_cleanup_orphaned_tags()
