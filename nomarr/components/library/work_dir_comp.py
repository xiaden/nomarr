"""Nomarr's own work folder inside a library: ``<root>/.ignore/nomarr``.

Every temp file Nomarr makes on the way to replacing a song (tag-write copies, backup
links, conversion output) goes here, so nothing of ours is left in song folders.
``.ignore`` is shared with other programs and scans skip it as a whole; Nomarr only
ever deletes inside its own ``nomarr`` folder, and empties it at startup, when no
write can be in flight.

Other programs (Lidarr, for one) watch the library's folders and can lose their watch
when a folder disappears. A tag write therefore makes and removes no folder: backup
links lie flat in ``bak/``, which is made once and stays.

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
    NOMARR_WORK_DIR_NAME,
    SHARED_IGNORE_DIR_NAME,
    WORK_BACKUP_DIR_NAME,
    WORK_BACKUP_NOTE_SUFFIX,
    WORK_BACKUP_SUFFIX,
)

logger = logging.getLogger(__name__)


def work_dir(library_root: Path) -> Path:
    """The library's Nomarr work folder (may not exist yet)."""
    return library_root / SHARED_IGNORE_DIR_NAME / NOMARR_WORK_DIR_NAME


def ensure_work_dir(library_root: Path) -> Path:
    """Create the work folder if needed and return it. Raises ``OSError`` if it cannot."""
    folder = work_dir(library_root)
    if not folder.is_dir():
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def same_device(a: Path, b: Path) -> bool:
    """Whether two existing paths are on one filesystem (so a rename between them works)."""
    return os.stat(a).st_dev == os.stat(b).st_dev


def temp_path_for(library_root: Path, target: Path, suffix: str) -> Path:
    """A fresh temp path that will later be renamed onto ``target``.

    In the work folder when it shares ``target``'s filesystem, otherwise a hidden
    sibling of ``target``. The name does not hold the song's own: that may already be as long as the
    file system allows. Raises ``OSError`` if the work folder cannot be made.
    """
    folder = ensure_work_dir(library_root)
    token = uuid.uuid4().hex
    if same_device(folder, target.parent):
        return folder / f"{token}{suffix}"
    return target.parent / f".{token}{suffix}"


def backup_path_for(library_root: Path) -> Path:
    """A fresh backup link path: ``bak/<token>.nomarr-bak``. Makes ``bak/`` only if it is missing.

    Raises ``OSError`` if the folder cannot be made.
    """
    folder = ensure_work_dir(library_root) / WORK_BACKUP_DIR_NAME
    if not folder.is_dir():
        folder.mkdir(exist_ok=True)
    return folder / f"{uuid.uuid4().hex}{WORK_BACKUP_SUFFIX}"


def _note_path(backup: Path) -> Path:
    return backup.with_name(backup.name.removesuffix(WORK_BACKUP_SUFFIX) + WORK_BACKUP_NOTE_SUFFIX)


def link_backup(library_root: Path, original: Path) -> Path:
    """Hard-link ``original`` into ``bak/`` and return the link.

    A note beside it holds the original's library-relative path. It is written before the
    link and stays as long as the link does, so whenever a write is cut off, startup can
    tell whose backup it finds. The path is stored as the file system's raw bytes, which
    need not be valid UTF-8. Raises ``OSError`` if the note or the link cannot be made.
    """
    path = backup_path_for(library_root)
    note = _note_path(path)
    try:
        note.write_bytes(os.fsencode(original.relative_to(library_root)))
        os.link(original, path)
    except OSError:
        with contextlib.suppress(OSError):
            note.unlink(missing_ok=True)
        raise
    return path


def discard_backup(backup: Path) -> None:
    """Remove a write's backup link, then its note; no folder is touched. Raises ``OSError`` if it cannot."""
    backup.unlink()
    _note_path(backup).unlink()


@dataclass
class ClearedWorkDir:
    """What emptying a work folder did."""

    removed: int = 0
    kept_backups: list[str] = field(default_factory=list)


def _clear_backup_folder(folder: Path, names: list[str], library_root: Path, result: ClearedWorkDir) -> list[str]:
    """Settle the backup links and notes among ``names``; return the names left for the generic sweep.

    A link goes with its note when the note's original exists. A link whose original is
    missing, or that has no readable note, is the only copy of that song: it stays and
    is reported. A note without a link goes.
    """
    present = set(names)
    rest: list[str] = []
    for name in names:
        path = folder / name
        if name.endswith(WORK_BACKUP_SUFFIX):
            note = _note_path(path)
            try:
                if note.name not in present:
                    result.kept_backups.append(str(path))
                    logger.warning("[work_dir] Kept %s: no note names its original, so this may be the only copy", path)
                    continue
                original = library_root / os.fsdecode(note.read_bytes())
                if not original.is_file():  # an empty note would name the library folder itself
                    result.kept_backups.append(str(path))
                    logger.warning(
                        "[work_dir] Kept %s: its original %s is missing, so this is the only copy", path, original
                    )
                    continue
                path.unlink()
                note.unlink()
                result.removed += 2
            except OSError as exc:
                logger.warning("[work_dir] Could not settle %s: %s", path, exc)
        elif name.endswith(WORK_BACKUP_NOTE_SUFFIX):
            if name.removesuffix(WORK_BACKUP_NOTE_SUFFIX) + WORK_BACKUP_SUFFIX in present:
                continue  # handled with its link
            rest.append(name)
        else:
            rest.append(name)
    return rest


def clear_work_dir(library_root: Path) -> ClearedWorkDir:
    """Empty the work folder at startup; keep a backup whose original is gone.

    Everything in it is left by a write that never finished. A backup link is
    deleted (with its note) only while its original exists: without the original it
    is the only copy of that song, so it stays and is reported. ``bak/`` itself stays.
    """
    result = ClearedWorkDir()
    folder = work_dir(library_root)
    if not folder.is_dir():
        return result
    backup_root = folder / WORK_BACKUP_DIR_NAME
    for dirpath, dirnames, filenames in os.walk(folder, topdown=False):
        here = Path(dirpath)
        if here.is_relative_to(backup_root):
            filenames = _clear_backup_folder(here, filenames, library_root, result)
        for name in filenames:
            path = here / name
            try:
                path.unlink()
                result.removed += 1
            except OSError as exc:
                logger.warning("[work_dir] Could not remove %s: %s", path, exc)
        for name in dirnames:
            if here / name != backup_root:
                with contextlib.suppress(OSError):
                    (here / name).rmdir()  # only succeeds when empty
    return result
