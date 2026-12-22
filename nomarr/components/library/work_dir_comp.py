"""Nomarr's own work folder inside a library: ``<root>/.ignore/nomarr``.

Every temp file Nomarr makes on the way to replacing a song (tag-write copies, backup
links, conversion output) goes here, so nothing of ours is left in song folders.
``.ignore`` is shared with other programs and scans skip it as a whole; Nomarr only
ever deletes inside its own ``nomarr`` folder, and empties it at startup, when no
write can be in flight.

A temp file is renamed onto the song when it is done, and a rename works only within
one filesystem. A song folder on another mount than the library root therefore gets
its temp file next to the song instead (hidden, non-audio name).
"""

from __future__ import annotations

import contextlib
import logging
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from nomarr.helpers.constants.library_layout import (
    BACKUP_LINK_ATTEMPTS,
    NOMARR_WORK_DIR_NAME,
    SHARED_IGNORE_DIR_NAME,
    WORK_BACKUP_DIR_NAME,
    WORK_BACKUP_SUFFIX,
)

logger = logging.getLogger(__name__)


def work_dir(library_root: Path) -> Path:
    """The library's Nomarr work folder (may not exist yet)."""
    return library_root / SHARED_IGNORE_DIR_NAME / NOMARR_WORK_DIR_NAME


def ensure_work_dir(library_root: Path) -> Path:
    """Create the work folder if needed and return it. Raises ``OSError`` if it cannot."""
    folder = work_dir(library_root)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def same_device(a: Path, b: Path) -> bool:
    """Whether two existing paths are on one filesystem (so a rename between them works)."""
    return os.stat(a).st_dev == os.stat(b).st_dev


def temp_path_for(library_root: Path, target: Path, suffix: str) -> Path:
    """A fresh temp path that will later be renamed onto ``target``.

    In the work folder when it shares ``target``'s filesystem, otherwise a hidden
    sibling of ``target``. Raises ``OSError`` if the work folder cannot be made.
    """
    folder = ensure_work_dir(library_root)
    token = uuid.uuid4().hex
    if same_device(folder, target.parent):
        return folder / f"{token}_{target.name}{suffix}"
    return target.parent / f".{target.name}.{token}{suffix}"


def backup_path_for(library_root: Path, original: Path) -> Path:
    """Where a backup link of ``original`` goes: ``bak/<library-relative path>.<token>.nomarr-bak``.

    The library-relative path is kept so startup can tell whether the original still
    exists. Parent folders are created. Raises ``OSError`` if they cannot be.
    """
    relative = original.relative_to(library_root)
    path = ensure_work_dir(library_root) / WORK_BACKUP_DIR_NAME / relative
    path = path.with_name(f"{path.name}.{uuid.uuid4().hex}{WORK_BACKUP_SUFFIX}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def link_backup(library_root: Path, original: Path) -> Path:
    """Hard-link ``original`` into the work folder's ``bak/`` and return the link.

    Writes run in parallel, and a finished write removes the folders it emptied
    (``discard_backup``), so the folder made here can vanish before the link lands.
    While the original still exists that is retried. Raises ``OSError`` otherwise.
    """
    for attempt in range(1, BACKUP_LINK_ATTEMPTS + 1):
        path = backup_path_for(library_root, original)
        try:
            os.link(original, path)
        except FileNotFoundError:
            if attempt == BACKUP_LINK_ATTEMPTS or not original.exists():
                raise
            continue
        return path
    raise AssertionError("unreachable")


def discard_backup(library_root: Path, backup: Path) -> None:
    """Remove a write's backup link and the ``bak/`` folders left empty by it.

    Removes from the link's folder up to ``bak/`` itself, stopping at the first that
    still holds anything. Raises ``OSError`` only if the link cannot be removed.
    """
    backup.unlink()
    stop = work_dir(library_root)
    folder = backup.parent
    while folder != stop and folder.is_relative_to(stop):
        try:
            folder.rmdir()
        except OSError:
            return  # not empty (another write's backup) or already gone
        folder = folder.parent


@dataclass
class ClearedWorkDir:
    """What emptying a work folder did."""

    removed: int = 0
    kept_backups: list[str] = field(default_factory=list)


def _original_of(backup: Path, backup_root: Path, library_root: Path) -> Path:
    relative = backup.relative_to(backup_root)
    name = relative.name.removesuffix(WORK_BACKUP_SUFFIX).rsplit(".", 1)[0]  # drop ".<token>"
    return library_root / relative.with_name(name)


def clear_work_dir(library_root: Path) -> ClearedWorkDir:
    """Empty the work folder at startup; keep a backup whose original is gone.

    Everything in it is left by a write that never finished. A backup link is
    deleted only while its original exists: without the original it is the only
    copy of that song, so it stays and is reported.
    """
    result = ClearedWorkDir()
    folder = work_dir(library_root)
    if not folder.is_dir():
        return result
    backup_root = folder / WORK_BACKUP_DIR_NAME
    for dirpath, dirnames, filenames in os.walk(folder, topdown=False):
        for name in filenames:
            path = Path(dirpath) / name
            try:
                if path.is_relative_to(backup_root) and name.endswith(WORK_BACKUP_SUFFIX):
                    original = _original_of(path, backup_root, library_root)
                    if not original.exists():
                        result.kept_backups.append(str(path))
                        continue
                path.unlink()
                result.removed += 1
            except OSError as exc:
                logger.warning("[work_dir] Could not remove %s: %s", path, exc)
        for name in dirnames:
            with contextlib.suppress(OSError):
                (Path(dirpath) / name).rmdir()  # only succeeds when empty
    for kept in result.kept_backups:
        logger.warning("[work_dir] Kept %s: its original is missing, so this is the only copy", kept)
    return result
