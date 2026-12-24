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
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.parametrize("deleted", [3, 0])
    @patch(f"{PATCH_BASE}.cleanup_orphaned_tags")
    @pytest.mark.proves(
        "Every count an operation can produce is reported, zeros included, so a caller can tell nothing happened from not being told."
    )
    def test_reports_the_tags_removed_zeros_included(self, mock_cleanup, deleted: int) -> None:
        mock_cleanup.return_value = TagCleanupResult(deleted=deleted, orphaned=deleted)

        assert cleanup_orphaned_tags_workflow(MagicMock()) == {"removed_tags": deleted}
