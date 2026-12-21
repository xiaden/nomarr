"""Unit tests for ``cleanup_orphaned_tags_wf``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import TagCleanupResult
from nomarr.workflows.library.cleanup_orphaned_tags_wf import cleanup_orphaned_tags_workflow

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

PATCH_BASE = "nomarr.workflows.library.cleanup_orphaned_tags_wf"


class TestCleanupOrphanedTagsWorkflow:
    """Tests for ``cleanup_orphaned_tags_workflow``."""

    @pytest.mark.spec("20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation")
    @patch(f"{PATCH_BASE}.cleanup_orphaned_tags")
    def test_reports_the_orphans_found_and_deleted(self, mock_cleanup) -> None:
        mock_cleanup.return_value = TagCleanupResult(deleted=3, orphaned=3)

        assert cleanup_orphaned_tags_workflow(MagicMock()) == {"orphaned_count": 3, "deleted_count": 3}
