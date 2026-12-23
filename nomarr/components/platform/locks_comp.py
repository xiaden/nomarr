"""Distributed lock helpers for platform workflows and components."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.helpers.dataclasses.app_dataclasses import LockEntry
from nomarr.helpers.exceptions import DuplicateEntityError
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def acquire_distributed_lock(
    db: Database,
    lock_type: str,
    resource_id: str,
    holder: str,
    ttl_seconds: int,
) -> bool:
    """Acquire a distributed lock when absent, expired, or already owned by the holder."""
    now = float(now_ms().value)
    expires_at = now + float(ttl_seconds * 1000)

    existing = db.app.get_lock(lock_type, resource_id)
    if existing is not None:
        if existing.expires_at >= now and existing.holder != holder:
            return False
        # Only the row that was read is removed: a lock another worker took over meanwhile stays.
        db.app.remove_lock_if_held(existing)

    try:
        if not db.app.acquire_lock(
            LockEntry(
                lock_type=lock_type,
                resource_id=resource_id,
                holder=holder,
                expires_at=expires_at,
                acquired_at=now,
                status="active",
            )
        ):
            return False
    except DuplicateEntityError:
        return False
    return True


def release_distributed_lock(db: Database, lock_type: str, resource_id: str, holder: str) -> bool:
    """Release a distributed lock only when it is still owned by the holder."""
    existing = db.app.get_lock(lock_type, resource_id)
    if existing is None or existing.holder != holder:
        return False

    return db.app.remove_lock_if_held(existing)


def reap_stale_locks(db: Database, worker_id: str) -> None:
    """Delete vector-promotion locks whose lifetime has run out; a live lock is never touched."""
    now = float(now_ms().value)
    for lock in db.app.list_locks():
        if lock.lock_type != "vector_promotion" or lock.expires_at >= now:
            continue
        if db.app.remove_lock_if_held(lock):
            logger.warning("[locks] %s reaped expired promotion lock for %s", worker_id, lock.resource_id)
