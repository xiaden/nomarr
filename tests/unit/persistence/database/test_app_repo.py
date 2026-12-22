"""Unit tests for AppRepository."""

from __future__ import annotations

from contextlib import contextmanager
from typing import cast
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select

from nomarr.helpers.dataclasses.app_dataclasses import (
    CapacityEstimate,
    GpuResourceSnapshot,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.worker_claim_dataclass import (
    ClaimRemovalRequest,
    WorkerClaim,
    WorkerClaimIdentity,
)
from nomarr.helpers.exceptions import DuplicateEntityError
from nomarr.persistence.database.app_repo import AppRepository
from nomarr.persistence.models.worker_restart_policy import WorkerRestartPolicy


def _make_identity(song_id: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="6b13a1b6-f86d-501e-aa19-30e3751e1211", name="lib", root_path="/music"),
        normalized_path=f"artist/song{song_id}.flac",
    )


def _claim_env(pg_session):
    """Wire an AppRepository with in-memory song/library mocks for claims tests.

    Returns ``(repo, register, unregister)`` where ``register(song_id)`` registers
    a resolvable ``SongIdentity`` for that storage song id and ``unregister`` makes
    it missing again.  The mocks resolve both directions (natural identity ->
    storage id for acquisition, storage id -> natural identity for listing).
    """
    repo = AppRepository(
        pg_session,
        song_repo=MagicMock(),
        library_repo=MagicMock(),
        song_state_repo=MagicMock(),
    )
    song_repo = cast("MagicMock", repo._song_repo)
    library_repo = cast("MagicMock", repo._library_repo)
    lib_id = 100
    library_row = {
        "id": lib_id,
        "library_uuid": "6b13a1b6-f86d-501e-aa19-30e3751e1211",
        "name": "lib",
        "path": "/music",
    }
    songs: dict[int, str] = {}

    def get_song_by_normalized_path(library_id: int, normalized_path: str) -> dict | None:
        for sid, path in songs.items():
            if path == normalized_path:
                return {"id": sid, "library_id": library_id, "normalized_path": normalized_path}
        return None

    def get_song(song_id: int) -> dict | None:
        if song_id not in songs:
            return None
        return {"id": song_id, "library_id": lib_id, "normalized_path": songs[song_id]}

    def get_song_ids_by_normalized_paths(identities: list[tuple[int, str]]) -> dict[tuple[int, str], int]:
        by_path = {path: sid for sid, path in songs.items()}
        return {(lid, path): by_path[path] for lid, path in identities if path in by_path}

    library_repo.get_library_by_uuid.return_value = library_row
    library_repo.get_library.return_value = library_row
    library_repo.get_library_ids_by_uuids.side_effect = lambda uuids: {
        u: lib_id for u in uuids if u == library_row["library_uuid"]
    }
    song_repo.get_song_by_normalized_path.side_effect = get_song_by_normalized_path
    song_repo.get_song_ids_by_normalized_paths.side_effect = get_song_ids_by_normalized_paths
    song_repo.get_song.side_effect = get_song

    def register(song_id: int) -> SongIdentity:
        identity = _make_identity(song_id)
        songs[song_id] = identity.normalized_path
        return identity

    def unregister(song_id: int) -> None:
        songs.pop(song_id, None)

    return repo, register, unregister


@pytest.mark.unit
@pytest.mark.integration
class TestAppRepository:
    """Tests for AppRepository CRUD and query methods."""

    # ── Lock ────────────────────────────────────────────────────

    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    def test_release_lock(self, pg_session) -> None:
        """release_lock should delete the lock."""
        repo = AppRepository(pg_session)
        repo.upsert_lock("resource3", {"value": {"holder": "worker1"}})
        repo.release_lock("resource3")
        result = repo.get_lock("resource3")
        assert result is None

    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    def test_acquire_lock_success(self, pg_session) -> None:
        """acquire_lock should return True on success."""
        repo = AppRepository(pg_session)
        result = repo.acquire_lock("resource4", {"value": {"holder": "worker1"}})
        assert result is True

    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    def test_acquire_lock_failure(self, pg_session) -> None:
        """acquire_lock should return False if lock already exists.

        SQLite does not provide pgcodes, so the real ``map_persistence_exceptions``
        translates UNIQUE violations to ``DatabaseStateError`` instead of
        ``DuplicateEntityError``.  We patch the context manager to simulate
        PostgreSQL behaviour (pgcode 23505 → DuplicateEntityError).
        """
        repo = AppRepository(pg_session)
        # First acquire succeeds (uses the real context manager)
        repo.upsert_lock("resource5", {"value": {"holder": "worker1"}})

        @contextmanager
        def _raise_duplicate(_session=None):
            raise DuplicateEntityError("Duplicate entity: lock already exists")
            yield  # unreachable, satisfies generator protocol

        # Patch so acquire_lock sees DuplicateEntityError (as PostgreSQL would)
        with patch(
            "nomarr.persistence.database.app_repo.map_persistence_exceptions",
            side_effect=_raise_duplicate,
        ):
            result = repo.acquire_lock("resource5", {"value": {"holder": "worker2"}})
        assert result is False

    # ── Health ──────────────────────────────────────────────────

    # ── Meta ────────────────────────────────────────────────────

    # ── Semantic meta helpers (config / schema / credentials) ──

    # ── Calibration ────────────────────────────────────────────

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    def test_get_calibration_version_nonexistent(self, pg_session) -> None:
        """get_calibration_version should return None when absent."""
        repo = AppRepository(pg_session)
        assert repo.get_calibration_version() is None

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    def test_set_and_get_calibration_version(self, pg_session) -> None:
        """set/get calibration version round-trips under its fixed key."""
        repo = AppRepository(pg_session)
        repo.set_calibration_version("abc123")
        assert repo.get_calibration_version() == "abc123"

    # ── VRAM limits ─────────────────────────────────────────────

    # ── Capacity estimates ──────────────────────────────────────

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_get_capacity_estimate_nonexistent(self, pg_session) -> None:
        """get_capacity_estimate should return None when absent."""
        repo = AppRepository(pg_session)
        assert repo.get_capacity_estimate("hash1") is None

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_set_and_get_capacity_estimate(self, pg_session) -> None:
        """capacity estimate round-trips under the ``capacity_estimate:`` prefix."""
        repo = AppRepository(pg_session)
        estimate = CapacityEstimate(
            model_set_hash="hash1",
            measured_backbone_vram_mb=1024,
            estimated_worker_ram_mb=2048,
            gpu_capable=True,
            is_conservative=False,
        )
        repo.set_capacity_estimate(estimate)

        result = repo.get_capacity_estimate("hash1")
        assert result == estimate

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_remove_capacity_estimate(self, pg_session) -> None:
        """remove_capacity_estimate should delete the row."""
        repo = AppRepository(pg_session)
        repo.set_capacity_estimate(
            CapacityEstimate(
                model_set_hash="hash1",
                measured_backbone_vram_mb=512,
                estimated_worker_ram_mb=1024,
                gpu_capable=False,
            )
        )
        repo.remove_capacity_estimate("hash1")
        assert repo.get_capacity_estimate("hash1") is None

    # ── GPU resource snapshot ───────────────────────────────────

    @pytest.mark.spec("20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se")
    def test_get_gpu_resource_snapshot_nonexistent(self, pg_session) -> None:
        """get_gpu_resource_snapshot should return None when absent."""
        repo = AppRepository(pg_session)
        assert repo.get_gpu_resource_snapshot() is None

    @pytest.mark.spec("20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se")
    def test_set_and_get_gpu_resource_snapshot(self, pg_session) -> None:
        """GPU snapshot round-trips under the fixed ``gpu_resources`` key."""
        repo = AppRepository(pg_session)
        repo.set_gpu_resource_snapshot(GpuResourceSnapshot(gpu_available=True, error_summary=None))
        result = repo.get_gpu_resource_snapshot()
        assert result == GpuResourceSnapshot(gpu_available=True, error_summary=None)

    @pytest.mark.spec("20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se")
    def test_set_and_get_gpu_resource_snapshot_with_error(self, pg_session) -> None:
        """GPU snapshot retains an error summary when the probe failed."""
        repo = AppRepository(pg_session)
        repo.set_gpu_resource_snapshot(GpuResourceSnapshot(gpu_available=False, error_summary="no vram"))
        result = repo.get_gpu_resource_snapshot()
        assert result == GpuResourceSnapshot(gpu_available=False, error_summary="no vram")

    # ── Worker system enabled ───────────────────────────────────

    # ── _delete_meta_keys_atomic ────────────────────────────────

    # ── Session ─────────────────────────────────────────────────

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    def test_insert_session(self, pg_session) -> None:
        """insert_session should batch insert sessions."""
        repo = AppRepository(pg_session)
        repo.insert_session(
            [
                {"id": "session1", "data": {"user": "admin"}, "expires_at": 2000},
                {"id": "session2", "data": {"user": "user"}, "expires_at": 3000},
            ]
        )
        result = repo.count_sessions()
        assert result >= 2

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    def test_delete_session(self, pg_session) -> None:
        """delete_session should remove the session."""
        repo = AppRepository(pg_session)
        repo.insert_session(
            [
                {"id": "session3", "data": {}, "expires_at": 2000},
            ]
        )
        repo.delete_session("session3")
        repo.count_sessions()
        # Verify it's gone by checking active sessions
        active = repo.get_active_sessions(1000, 100)
        ids = {s["id"] for s in active}
        assert "session3" not in ids

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    def test_get_sessions_expiring_before(self, pg_session) -> None:
        """get_sessions_expiring_before should return sessions before timestamp."""
        repo = AppRepository(pg_session)
        repo.insert_session(
            [
                {"id": "session4", "data": {}, "expires_at": 1000},
                {"id": "session5", "data": {}, "expires_at": 2000},
                {"id": "session6", "data": {}, "expires_at": 3000},
            ]
        )
        result = repo.get_sessions_expiring_before(2500, 100)
        ids = {s["id"] for s in result}
        assert "session4" in ids
        assert "session5" in ids
        assert "session6" not in ids

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    def test_get_active_sessions(self, pg_session) -> None:
        """get_active_sessions should return sessions not yet expired."""
        repo = AppRepository(pg_session)
        repo.insert_session(
            [
                {"id": "session7", "data": {}, "expires_at": 1000},
                {"id": "session8", "data": {}, "expires_at": 2000},
                {"id": "session9", "data": {}, "expires_at": 3000},
            ]
        )
        result = repo.get_active_sessions(1500, 100)
        ids = {s["id"] for s in result}
        assert "session7" not in ids
        assert "session8" in ids
        assert "session9" in ids

    # ── Worker claims ───────────────────────────────────────────

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_acquire_claim_inserts_new_claim(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        claim = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=5000)

        assert repo._acquire_claim(claim, now_ms=5000, lease_ms=1000) is True
        claims = repo._list_claims()
        assert len(claims) == 1
        assert claims[0].identity.worker_id == "worker1"
        assert claims[0].identity.claim_type is None
        assert claims[0].claimed_at_ms == 5000
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_acquire_claim_active_contention_returns_false(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        first = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=4500)
        assert repo._acquire_claim(first, now_ms=5000, lease_ms=1000) is True
        # worker1's claim is still active (4500 >= 5000-1000) -> blocked.
        other = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker2"), claimed_at_ms=0)
        assert repo._acquire_claim(other, now_ms=5000, lease_ms=1000) is False
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_acquire_claim_replaces_expired_claim(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        first = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=1000)
        assert repo._acquire_claim(first, now_ms=1000, lease_ms=1000) is True
        thief = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker2"), claimed_at_ms=0)
        assert repo._acquire_claim(thief, now_ms=5000, lease_ms=1000) is True
        claims = repo._list_claims()
        assert len(claims) == 1
        assert claims[0].identity.worker_id == "worker2"
        assert claims[0].claimed_at_ms == 5000

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_acquire_claim_enforces_single_active_across_typed_and_untyped(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        untyped = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=4500)
        assert repo._acquire_claim(untyped, now_ms=5000, lease_ms=1000) is True
        # A typed claim on the same song conflicts with the active untyped claim.
        typed = WorkerClaim(
            identity=WorkerClaimIdentity(song=song, worker_id="worker2", claim_type="reconcile"),
            claimed_at_ms=0,
        )
        assert repo._acquire_claim(typed, now_ms=5000, lease_ms=1000) is False
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_acquire_claim_cross_type_replaces_expired_claim(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        untyped = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=1000)
        assert repo._acquire_claim(untyped, now_ms=1000, lease_ms=1000) is True
        reconcile = WorkerClaim(
            identity=WorkerClaimIdentity(song=song, worker_id="worker2", claim_type="reconcile"),
            claimed_at_ms=0,
        )
        assert repo._acquire_claim(reconcile, now_ms=5000, lease_ms=1000) is True
        claims = repo._list_claims()
        assert len(claims) == 1
        assert claims[0].identity.claim_type == "reconcile"
        assert claims[0].identity.worker_id == "worker2"

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claim_exact_ownership(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        identity = WorkerClaimIdentity(song=song, worker_id="worker1")
        claim = WorkerClaim(identity=identity, claimed_at_ms=5000)
        assert repo._acquire_claim(claim, now_ms=5000, lease_ms=None) is True
        assert repo._remove_claim(identity) is True
        assert repo._remove_claim(identity) is False
        assert repo._count_claims() == 0

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claim_wrong_worker_leaves_claim(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        song = register(1)
        claim = WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id="worker1"), claimed_at_ms=5000)
        assert repo._acquire_claim(claim, now_ms=5000, lease_ms=None) is True
        wrong = WorkerClaimIdentity(song=song, worker_id="other")
        assert repo._remove_claim(wrong) is False
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_by_worker(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        s2 = register(2)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="w1"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s2, worker_id="w2"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        deleted = repo._remove_claims(ClaimRemovalRequest(worker_ids=("w1",)))
        assert deleted == 1
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un")
    def test_song_ids_resolve_in_one_batch(self, pg_session) -> None:
        # Spec: "Repair tags" marks every song of a library; resolving each song with its own
        # query took 140 s for 46k songs, so ids resolve set-based, in input order, misses left out.
        repo, register, _ = _claim_env(pg_session)
        s1, s2 = register(1), register(2)
        missing = _make_identity(3)
        song_repo = cast("MagicMock", repo._song_repo)

        resolved = repo._resolve_song_ids_map([s2, missing, s1, s2])

        assert resolved == {s2: 2, s1: 1}
        assert list(resolved) == [s2, s1]
        song_repo.get_song_ids_by_normalized_paths.assert_called_once()
        song_repo.get_song_by_normalized_path.assert_not_called()

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_by_song(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        s2 = register(2)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="w1"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s2, worker_id="w2"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        deleted = repo._remove_claims(ClaimRemovalRequest(songs=(s1,)))
        assert deleted == 1
        assert repo._count_claims() == 1

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_stale_workers(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        s2 = register(2)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="active"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s2, worker_id="dead"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo.upsert_health("active", {"status": "healthy", "last_seen": 5000})
        deleted = repo._remove_claims(ClaimRemovalRequest(stale_workers_before_ms=4000))
        assert deleted == 1
        assert {c.identity.worker_id for c in repo._list_claims()} == {"active"}

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_remove_missing_songs(self, pg_session) -> None:
        repo, register, unregister = _claim_env(pg_session)
        s1 = register(1)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="w1"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        unregister(1)  # song no longer exists
        deleted = repo._remove_claims(ClaimRemovalRequest(remove_missing_songs=True))
        assert deleted == 1
        assert repo._count_claims() == 0

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_remove_completed_songs(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="w1"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo._song_state_repo.list_songs_in_state.return_value = [1]
        deleted = repo._remove_claims(ClaimRemovalRequest(remove_completed_songs=True))
        assert deleted == 1
        assert repo._count_claims() == 0

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_remove_errored_songs(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        repo._acquire_claim(
            WorkerClaim(identity=WorkerClaimIdentity(song=s1, worker_id="w1"), claimed_at_ms=1000),
            now_ms=1000,
            lease_ms=None,
        )
        repo._song_state_repo.list_songs_in_state.return_value = [1]
        deleted = repo._remove_claims(ClaimRemovalRequest(remove_errored_songs=True))
        assert deleted == 1
        assert repo._count_claims() == 0

    @pytest.mark.spec("20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release")
    def test_remove_claims_preserves_active_reconcile_claims(self, pg_session) -> None:
        repo, register, _ = _claim_env(pg_session)
        s1 = register(1)
        reconcile = WorkerClaim(
            identity=WorkerClaimIdentity(song=s1, worker_id="w1", claim_type="reconcile"),
            claimed_at_ms=1000,
        )
        assert repo._acquire_claim(reconcile, now_ms=1000, lease_ms=None) is True
        repo._song_state_repo.list_songs_in_state.return_value = [1]
        deleted = repo._remove_claims(ClaimRemovalRequest(remove_completed_songs=True))
        assert deleted == 0
        assert repo._count_claims() == 1

    # ── Migrations ──────────────────────────────────────────────

    # ── VRAM promises ───────────────────────────────────────────

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_insert_vram_promise(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        repo.insert_vram_promise(
            worker_id="worker1",
            pid=12345,
            model_path="/models/test.pt",
            promised_mb=1024,
            total_mb=8192,
            used_mb=2048,
        )

        result = repo.get_vram_promises()
        assert any(p.worker_id == "worker1" and p.model_path == "/models/test.pt" for p in result)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_get_vram_promises(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        repo.insert_vram_promise(
            worker_id="worker1",
            pid=12345,
            model_path="/models/test.pt",
            promised_mb=1024,
            total_mb=8192,
            used_mb=2048,
        )

        result = repo.get_vram_promises()
        assert len(result) >= 1
        assert all(not hasattr(p, "id") for p in result)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_delete_vram_promise_by_worker_model(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        for worker_id, model_path in (
            ("worker1", "/models/test.pt"),
            ("worker1", "/models/test.pt"),
            ("worker2", "/models/test.pt"),
        ):
            repo.insert_vram_promise(
                worker_id=worker_id,
                pid=12345,
                model_path=model_path,
                promised_mb=1024,
                total_mb=8192,
                used_mb=2048,
            )

        deleted = repo.delete_vram_promise_by_worker_model("worker1", "/models/test.pt")

        assert deleted == 2
        result = repo.get_vram_promises()
        assert not any(p.worker_id == "worker1" for p in result)
        assert any(p.worker_id == "worker2" for p in result)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_delete_vram_promises_by_worker(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        for worker_id in ("worker1", "worker1", "worker2"):
            repo.insert_vram_promise(
                worker_id=worker_id,
                pid=12345,
                model_path="/models/test.pt",
                promised_mb=1024,
                total_mb=8192,
                used_mb=2048,
            )

        deleted = repo.delete_vram_promises_by_worker("worker1")

        assert deleted == 2
        result = repo.get_vram_promises()
        assert not any(p.worker_id == "worker1" for p in result)
        assert any(p.worker_id == "worker2" for p in result)

    # ── Worker restart policy ───────────────────────────────────

    @pytest.mark.spec("20261221-073411-the-persisted-worker-restart-count-is-incremented-atomically-per-compone")
    def test_upsert_worker_restart_policy_insert_and_update(self, pg_session) -> None:
        """Restart policy writes insert once and update the same component row."""
        repo = AppRepository(pg_session)

        repo.upsert_worker_restart_policy("worker-1", {"restart_count": 1})
        repo.upsert_worker_restart_policy("worker-1", {"restart_count": 2, "failed": True})

        result = repo.get_worker_restart_policy("worker-1")
        assert result == {"restart_count": 2, "failed": True}
        rows = pg_session.execute(
            select(WorkerRestartPolicy).where(WorkerRestartPolicy.component_id == "worker-1")
        ).all()
        assert len(rows) == 1

    @pytest.mark.spec("20261221-073411-the-persisted-worker-restart-count-is-incremented-atomically-per-compone")
    def test_increment_worker_restart_policy_is_atomic_and_preserves_failure_fields(self, pg_session) -> None:
        """Each repository increment is applied to the persisted JSON counter."""
        repo = AppRepository(pg_session)
        repo.upsert_worker_restart_policy("worker-1", {"restart_count": 4, "failure_reason": "crash"})

        first = repo.increment_worker_restart_policy("worker-1", timestamp_wall_ms=100)
        second = repo.increment_worker_restart_policy("worker-1", timestamp_wall_ms=200)

        assert first["restart_count"] == 5
        assert second["restart_count"] == 6
        assert second["failure_reason"] == "crash"
        assert second["last_restart_wall_ms"] == 200

    # ── maintenance ─────────────────────────────────────────────

    @pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
    def test_delete_sessions_by_ids(self, pg_session) -> None:
        """delete_sessions_by_ids should batch delete sessions."""
        repo = AppRepository(pg_session)
        repo.insert_session(
            [
                {"id": "session20", "data": {}, "expires_at": 2000},
                {"id": "session21", "data": {}, "expires_at": 3000},
                {"id": "session22", "data": {}, "expires_at": 4000},
            ]
        )
        repo.delete_sessions_by_ids(["session20", "session21"])
        repo.count_sessions()
        # Verify session22 still exists
        active = repo.get_active_sessions(1000, 100)
        ids = {s["id"] for s in active}
        assert "session22" in ids


@pytest.mark.unit
@pytest.mark.integration
class TestNavidromeEnrolmentStorage:
    """Spec: a Navidrome enrolment code is spent exactly once (nomarr-navidrome-plugin README, Enrolment)."""

    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    def test_enrolment_code_is_single_use(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        repo.put_navidrome_enrolment_code("h1", 123)
        assert repo.take_navidrome_enrolment_code("h1") == 123
        assert repo.take_navidrome_enrolment_code("h1") is None

    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    def test_clients_are_listed_and_revoked(self, pg_session) -> None:
        repo = AppRepository(pg_session)
        repo.put_navidrome_client("c1", {"secret_hash": "x", "name": "pod", "created_at": 1})
        assert repo.list_navidrome_clients() == {"c1": {"secret_hash": "x", "name": "pod", "created_at": 1}}
        assert repo.delete_navidrome_client("c1") is True
        assert repo.get_navidrome_client("c1") is None
        assert repo.delete_navidrome_client("c1") is False


@pytest.mark.spec("20261221-145533-clearing-research-deletes-every-experiment-its-votes-and-its-history-and")
@pytest.mark.unit
def test_clearing_research_removes_each_experiment_and_keeps_curate_and_calibration(pg_session) -> None:
    """See the record this names."""
    repo = AppRepository(pg_session)
    experiment = {"experiment": {"id": "e1"}, "history": [{"id": "e0"}]}
    repo.set_compare_state(experiment)
    repo.set_duel_state(experiment)
    repo.set_mood_duel_state(experiment)
    repo.set_sound_check_kept(["kept-1"])
    repo.set_calibration_version("abc123")

    for _ in range(2):  # repeating it is harmless
        repo.clear_compare_state()
        repo.clear_duel_state()
        repo.clear_mood_duel_state()

    assert (repo.get_compare_state(), repo.get_duel_state(), repo.get_mood_duel_state()) == ({}, {}, {})
    assert repo.get_sound_check_kept() == ["kept-1"]
    assert repo.get_calibration_version() == "abc123"
