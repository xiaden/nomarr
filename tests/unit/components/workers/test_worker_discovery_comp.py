"""Tests for nomarr.components.workers.worker_discovery_comp module."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.workers.worker_discovery_comp import (
    discover_and_claim_file,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity


def _identity(song_id: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="691ebf37-b1e4-5244-a9c0-4758c39eaab6", name="Test Library"),
        normalized_path=f"song-{song_id}.mp3",
    )


class TestDiscoverAndClaimFile:
    """Tests for the combined discover+claim helper."""

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker")
    @pytest.mark.unit
    def test_returns_none_when_claim_conflicts(self) -> None:
        mock_db = MagicMock()
        with (
            patch(
                "nomarr.components.workers.worker_discovery_comp.discover_next_file",
                return_value=SimpleNamespace(identity=_identity(123)),
            ) as mock_discover,
            patch(
                "nomarr.components.workers.worker_discovery_comp.claim_file",
                return_value=False,
            ) as mock_claim,
        ):
            result = discover_and_claim_file(mock_db, "worker:tag:0")

        assert result is None
        mock_discover.assert_called_once_with(mock_db)
        mock_claim.assert_called_once_with(mock_db, _identity(123), "worker:tag:0")
