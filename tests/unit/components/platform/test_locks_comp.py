"""Tests for ``nomarr.components.platform.locks_comp``."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.components.platform.locks_comp import (
    acquire_distributed_lock,
    reap_stale_locks,
    release_distributed_lock,
)
from nomarr.helpers.dataclasses.app_dataclasses import LockEntry


@pytest.mark.unit
class TestAcquireDistributedLock:
    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    @pytest.mark.proves("A lock is taken over only when it has expired, and only the lock that was read")
    def test_returns_false_when_active_lock_is_held_by_other_owner(self) -> None:
        db = MagicMock()
        db.app.get_lock.return_value = LockEntry("vector_promotion", "file-1", "worker-2", 10_000.0, 1_000.0, "active")

        with patch(
            "nomarr.components.platform.locks_comp.now_ms",
            return_value=SimpleNamespace(value=9_000),
        ):
            result = acquire_distributed_lock(db, "vector_promotion", "file-1", "worker-1", 30)

        assert result is False
        db.app.remove_lock_if_held.assert_not_called()
        db.app.acquire_lock.assert_not_called()

    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    @pytest.mark.proves("A lock is taken over only when it has expired, and only the lock that was read")
    def test_releases_expired_lock_before_reacquiring(self) -> None:
        db = MagicMock()
        db.app.get_lock.return_value = LockEntry("vector_promotion", "file-1", "worker-2", 5_000.0, 1_000.0, "active")

        with patch(
            "nomarr.components.platform.locks_comp.now_ms",
            return_value=SimpleNamespace(value=9_000),
        ):
            result = acquire_distributed_lock(db, "vector_promotion", "file-1", "worker-1", 30)

        assert result is True
        db.app.remove_lock_if_held.assert_called_once_with(db.app.get_lock.return_value)
        db.app.acquire_lock.assert_called_once()


@pytest.mark.unit
class TestReleaseDistributedLock:
    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    @pytest.mark.proves("only the lock that was read")
    def test_releases_lock_for_matching_owner(self) -> None:
        db = MagicMock()
        held = LockEntry("vector_promotion", "file-1", "worker-1", 10_000.0, 1_000.0, "active")
        db.app.get_lock.return_value = held
        db.app.remove_lock_if_held.return_value = True

        result = release_distributed_lock(db, "vector_promotion", "file-1", "worker-1")

        assert result is True
        db.app.remove_lock_if_held.assert_called_once_with(held)

    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    @pytest.mark.proves("A lock is released only by its holder.")
    def test_returns_false_for_missing_or_foreign_lock(self) -> None:
        db = MagicMock()
        db.app.get_lock.return_value = LockEntry("vector_promotion", "file-1", "worker-2", 10_000.0, 1_000.0, "active")

        result = release_distributed_lock(db, "vector_promotion", "file-1", "worker-1")

        assert result is False
        db.app.remove_lock_if_held.assert_not_called()


@pytest.mark.unit
class TestReapStaleLocks:
    @pytest.mark.spec("20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea")
    @pytest.mark.proves(
        "A worker that died leaves its lock behind; it is removed once it has expired, and a live lock never is."
    )
    def test_reaps_only_expired_vector_promotion_locks_never_a_live_one(self) -> None:
        db = MagicMock()
        expired = LockEntry("vector_promotion", "file-1", "worker-1", 5_000.0, 100.0, "active")
        live_but_old = LockEntry("vector_promotion", "file-2", "worker-1", 50_000.0, 100.0, "active")
        other = LockEntry("other", "file-3", "worker-1", 5_000.0, 100.0, "active")
        db.app.list_locks.return_value = [expired, live_but_old, other]
        db.app.remove_lock_if_held.return_value = True

        with patch(
            "nomarr.components.platform.locks_comp.now_ms",
            return_value=SimpleNamespace(value=10_000),
        ):
            reap_stale_locks(db, "worker-1")

        assert db.app.remove_lock_if_held.call_args_list == [call(expired)]
