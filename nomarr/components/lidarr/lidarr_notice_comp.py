"""Telling Lidarr about files Nomarr renamed, replaced or removed.

A conversion calls :func:`note_converted_file` for each file it puts in place, and duplicate removal
calls it for each file it deletes. That only
remembers the file's folder in the database (never waits for Lidarr, never raises), and only
while the connection is on. :func:`flush_notices` sends the remembered folders to Lidarr as
rescan commands; folders Lidarr did not take stay remembered and are retried with a growing wait.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from nomarr.components.lidarr.lidarr_client_comp import LidarrError
from nomarr.components.lidarr.lidarr_match_comp import LidarrCatalog
from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_NOTICE_BATCH,
    LIDARR_NOTICE_MAX_QUEUED,
    LIDARR_NOTICE_RETRY_MAX_S,
    LIDARR_NOTICE_RETRY_S,
)
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.components.lidarr.lidarr_client_comp import LidarrClient
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FlushResult:
    """What one flush did, in folders."""

    reported: int = 0  # Lidarr was told
    ignored: int = 0  # not in a folder Lidarr manages: nothing to tell
    failed: int = 0  # kept for a retry
    error: str | None = None


def connection_enabled(db: Database) -> bool:
    """Whether Settings has the Lidarr connection on (read from the stored setting)."""
    option = db.app.get_config_option("lidarr_enabled")
    return option is not None and str(option.value).strip().lower() == "true"


def note_converted_file(db: Database, new_path: str) -> None:
    """Remember that the file at *new_path* was put in place, replaced or deleted by Nomarr, for Lidarr to be told.

    Used after a format conversion (the new file's path) and after duplicate removal (the deleted file's
    path); either way it is the folder that is queued. Does nothing when the connection is off (or Lidarr
    is not set up at all). Never raises: Lidarr is not the caller's business.
    """
    try:
        if connection_enabled(db):
            queued = db.lidarr.queue_folders([str(Path(new_path).parent)], max_queued=LIDARR_NOTICE_MAX_QUEUED)
            if queued == 0 and db.lidarr.count_queued_folders() >= LIDARR_NOTICE_MAX_QUEUED:
                logger.warning("[lidarr] Notice queue is full; folder of %s not queued", new_path)
    except Exception:
        logger.exception("[lidarr] Could not queue a notice for %s", new_path)


def _library_root(folder: str, roots: list[str]) -> str | None:
    """The longest library root holding *folder*."""
    held = [r.rstrip("/") for r in roots if folder == r.rstrip("/") or folder.startswith(r.rstrip("/") + "/")]
    return max(held, key=len) if held else None


def flush_notices(
    db: Database, client: LidarrClient, path_map: tuple[tuple[str, str], ...], *, limit: int = LIDARR_NOTICE_BATCH * 20
) -> FlushResult:
    """Send due folders to Lidarr. Folders it manages become one rescan command per batch."""
    read_at = now_ms().value  # a folder queued again after this stays queued (see folders_reported)
    due = db.lidarr.due_folders(limit)
    if not due:
        return FlushResult()
    roots = [lib.root_path for lib in db.library.list_libraries()]
    try:
        catalog = LidarrCatalog(client, path_map)
        lidarr_folders: dict[str, list[str]] = {}  # Lidarr folder -> the queued folders it stands for
        ignored: list[str] = []
        for folder in due:
            root = _library_root(folder, roots)
            targets = catalog.managed_folders(folder, root) if root is not None else []
            if not targets:
                ignored.append(folder)
            for target in targets:
                lidarr_folders.setdefault(target, []).append(folder)
    except LidarrError as exc:
        db.lidarr.folders_failed(due, str(exc), retry_s=LIDARR_NOTICE_RETRY_S, retry_max_s=LIDARR_NOTICE_RETRY_MAX_S)
        return FlushResult(failed=len(due), error=str(exc))

    db.lidarr.folders_reported(ignored, read_at=read_at)
    reported = failed = 0
    error: str | None = None
    items = sorted(lidarr_folders)
    for start in range(0, len(items), LIDARR_NOTICE_BATCH):
        batch = items[start : start + LIDARR_NOTICE_BATCH]
        stood_for = sorted({f for target in batch for f in lidarr_folders[target]})
        try:
            client.rescan_folders(batch)
        except LidarrError as exc:
            error = str(exc)
            db.lidarr.folders_failed(
                stood_for, error, retry_s=LIDARR_NOTICE_RETRY_S, retry_max_s=LIDARR_NOTICE_RETRY_MAX_S
            )
            failed += len(stood_for)
            continue
        db.lidarr.folders_reported(stood_for, read_at=read_at)
        reported += len(stood_for)
    return FlushResult(reported=reported, ignored=len(ignored), failed=failed, error=error)
