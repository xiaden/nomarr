"""Tests for nomarr.components.workers.worker_discovery_comp module."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.workers.worker_discovery_comp import (
    cleanup_stale_claims,
    discover_and_claim_file,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.worker_claim_dataclass import ClaimRemovalRequest, WorkerClaim, WorkerClaimIdentity


def _identity(song_id: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="691ebf37-b1e4-5244-a9c0-4758c39eaab6", name="Test Library"),
        normalized_path=f"song-{song_id}.mp3",
    )


def _untyped_claim(song_id: int, worker_id: str, claimed_at_ms: int) -> WorkerClaim:
    return WorkerClaim(
        identity=WorkerClaimIdentity(song=_identity(song_id), worker_id=worker_id, claim_type=None),
        claimed_at_ms=claimed_at_ms,
    )


class TestCleanupStaleClaims:
    """Tests for cleanup_stale_claims."""

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    @pytest.mark.unit
    def test_uses_complete_removal_intent(self) -> None:
        mock_db = MagicMock()
        mock_db.app.remove_claims.return_value = 3
        with patch(
            "nomarr.components.workers.worker_discovery_comp.now_ms",
            return_value=SimpleNamespace(value=10000),
        ):
            result = cleanup_stale_claims(mock_db, heartbeat_timeout_ms=1000)

        assert result == 3
        mock_db.app.remove_claims.assert_called_once_with(
            ClaimRemovalRequest(
                stale_workers_before_ms=9000,
                remove_missing_songs=True,
                remove_completed_songs=True,
                remove_errored_songs=True,
            )
        )
        mock_db.app.list_claims.assert_not_called()
        mock_db.app.list_worker_health.assert_not_called()
        mock_db.library.list_songs_by_ids.assert_not_called()


class TestDiscoverAndClaimFile:
    """Tests for the combined discover+claim helper."""

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    @pytest.mark.unit
    def test_returns_file_id_when_discovered_and_claimed(self) -> None:
        mock_db = MagicMock()
        with (
            patch(
                "nomarr.components.workers.worker_discovery_comp.discover_next_file",
                return_value=SimpleNamespace(identity=_identity(123)),
            ) as mock_discover,
            patch(
                "nomarr.components.workers.worker_discovery_comp.claim_file",
                return_value=True,
            ) as mock_claim,
        ):
            result = discover_and_claim_file(mock_db, "worker:tag:0")

        assert result == _identity(123)
        mock_discover.assert_called_once_with(mock_db)
        mock_claim.assert_called_once_with(mock_db, _identity(123), "worker:tag:0")

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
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
