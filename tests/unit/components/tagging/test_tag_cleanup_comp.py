"""Tests for nomarr.components.tagging.tag_cleanup_comp module.

Asserts the migrated domain-facing API. ``count_orphaned_tags`` is the
non-destructive count-only read intent backing ``dry_run=True`` previews;
``cleanup_orphaned_tags`` delegates the whole orphan discovery + deletion to
the sealed facade intent ``db.library.admin_cleanup_orphaned_tags() ->
TagCleanupResult(deleted, orphaned)``. No integer tag-id bookkeeping remains.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tag_cleanup_comp import count_orphaned_tags


class TestCountOrphanedTags:
    """Tests for count_orphaned_tags (non-destructive dry_run read intent)."""

    @pytest.mark.spec("20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_never_deletes(self) -> None:
        mock_db = MagicMock()
        mock_db.library.count_orphaned_tags.return_value = 2

        count_orphaned_tags(mock_db)

        mock_db.library.admin_cleanup_orphaned_tags.assert_not_called()
