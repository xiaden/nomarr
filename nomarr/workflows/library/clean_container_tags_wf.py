"""Put right the tags conversion copied from another container (Curate → Formats).

Other containers' fields are removed, and MusicBrainz tags get the names the file's own format uses.

Only Opus, Ogg, FLAC and MP3 files are looked at, picked by extension before
anything is opened: an MP4's fields are its own, and on a library that is
mostly M4A, reading every file just to skip it would be most of the run. Each
file is read first; only a file that carries such tags is claimed, checked
again against the database's record of it, and rewritten through the tag
writer's safe write (copy, change, verify, swap), so a crash or a network
hiccup mid-save cannot corrupt it. Its new size and modified time are stored,
so the next scan does not treat it as changed. Nothing in the database's tags
changes: those fields were never imported, and the MusicBrainz tags are read under either name.

Files run ``CLEAN_CONCURRENCY`` at a time, because each is a few network round
trips on a NAS-backed library; the counts are kept on the job's thread.
"""

from __future__ import annotations

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from nomarr.components.conversion.container_tags_comp import CLEANABLE_EXTENSIONS, clean_file
from nomarr.components.conversion.format_plan_comp import songs_in_scope
from nomarr.components.infrastructure.path_comp import build_library_path_from_db
from nomarr.components.library.file_changed_comp import changed_on_disk
from nomarr.components.library.move_detection_comp import relocate_song, song_identity_for
from nomarr.components.tagging.safe_write_comp import safe_write_tags
from nomarr.components.workers.worker_discovery_comp import claim_file, release_claim
from nomarr.helpers.constants.concurrency_limits import CLEAN_CONCURRENCY
from nomarr.helpers.constants.file_failure_text import UNEXPECTED_FAILURE_TEXT, UNREADABLE_FILE_TEXT
from nomarr.helpers.dto.format_conversion_dto import ConversionFailure, TagCleanResult

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_MAX_LISTED_FAILURES = 200


@dataclass(frozen=True)
class _Outcome:
    kind: Literal["clean", "cleaned", "skipped", "busy", "failed", "not_started"]
    reason: str = ""
    removed: tuple[str, ...] = field(default_factory=tuple)
    renamed: bool = False


def clean_container_tags_workflow(
    db: Database,
    library: Library,
    *,
    folder: str | None,
    stop_event: threading.Event,
    progress: Callable[..., None],
    worker_id: str,
) -> TagCleanResult:
    """Remove container and encoder fields from the tags of every file in *library* (or under *folder*)."""
    in_scope = songs_in_scope(db, library, folder)
    songs = [song for song in in_scope if Path(song.path).suffix.lower() in CLEANABLE_EXTENSIONS]
    result = TagCleanResult(files=len(songs))
    progress(total=len(songs), done=0, current=None)
    logger.info(
        "[clean-tags] %s: checking %d of %d files (the rest are MP4 or other formats)",
        library.name,
        len(songs),
        len(in_scope),
    )
    library_root = Path(library.root_path)

    pending = iter(songs)
    in_flight: dict[Future[_Outcome], Song] = {}
    done = 0
    with ThreadPoolExecutor(max_workers=CLEAN_CONCURRENCY, thread_name_prefix="nomarr-clean-tags") as pool:
        while True:
            while len(in_flight) < CLEAN_CONCURRENCY * 2 and not stop_event.is_set():
                song = next(pending, None)
                if song is None:
                    break
                in_flight[pool.submit(_clean_one, db, library, library_root, song, worker_id, stop_event)] = song
            if not in_flight:
                break
            finished, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in finished:
                song = in_flight.pop(future)
                _count(result, song, future)
                if future.exception() is None and future.result().kind == "not_started":
                    continue
                done += 1
                progress(done=done, current=song.normalized_path, cleaned=result.cleaned, failed=result.failed)
    result.cancelled = stop_event.is_set()
    logger.info(
        "[clean-tags] %s: cleaned %d of %d files, failed %d, busy %d%s",
        library.name,
        result.cleaned,
        result.files,
        result.failed,
        result.busy,
        " (cancelled)" if result.cancelled else "",
    )
    return result


def _count(result: TagCleanResult, song: Song, future: Future[_Outcome]) -> None:
    """Add one file's outcome to the job's counts (job thread)."""
    try:
        outcome = future.result()
    except Exception as exc:  # one file's error does not stop the job
        logger.error("[clean-tags] Unexpected error on %s: %s", song.normalized_path, exc)
        outcome = _Outcome("failed", reason=UNEXPECTED_FAILURE_TEXT)
    if outcome.kind == "cleaned":
        result.cleaned += 1
        result.renamed += outcome.renamed
        for name in outcome.removed:
            key = name.lower()
            result.removed[key] = result.removed.get(key, 0) + 1
    elif outcome.kind == "skipped":
        result.skipped += 1
    elif outcome.kind == "busy":
        result.busy += 1
    elif outcome.kind == "failed":
        logger.warning("[clean-tags] Failed %s: %s", song.normalized_path, outcome.reason)
        result.failed += 1
        if len(result.failures) < _MAX_LISTED_FAILURES:
            result.failures.append(ConversionFailure(path=song.normalized_path, reason=outcome.reason))


def _clean_one(
    db: Database, library: Library, library_root: Path, song: Song, worker_id: str, stop_event: threading.Event
) -> _Outcome:
    """Check one file and clean it if it needs it (pool thread).

    A file still queued when the job is stopped is left untouched: the stop can come after it was submitted.
    """
    if stop_event.is_set():
        db.release_thread_session()
        return _Outcome("not_started")
    try:
        return _clean(db, library, library_root, song, worker_id)
    finally:
        db.release_thread_session()


def _clean(db: Database, library: Library, library_root: Path, song: Song, worker_id: str) -> _Outcome:
    path = Path(song.path)
    if changed_on_disk(path, song):
        return _Outcome("skipped")
    try:
        found = clean_file(path, dry_run=True)
    except Exception as exc:
        logger.warning("[clean-tags] Could not read %s: %s", song.normalized_path, exc)
        return _Outcome("failed", reason=UNREADABLE_FILE_TEXT)
    if not found.dirty:
        return _Outcome("clean")

    identity = song_identity_for(library, song.normalized_path)
    if not claim_file(db, identity, worker_id):
        return _Outcome("busy")
    try:
        if changed_on_disk(path, song):  # it changed between the read and the claim
            return _Outcome("skipped")
        library_path = build_library_path_from_db(stored_path=song.path, db=db, library_id=library.name)

        def write_fn(temp: Path) -> None:
            clean_file(temp)

        written = safe_write_tags(library_path, library_root, write_fn, song.modified_time, song.file_size)
        if not written.success:
            logger.warning(
                "[clean-tags] Could not write %s: %s", song.normalized_path, written.error or "unknown error"
            )
            return _Outcome("failed", reason="the file could not be written; it was left as it was")
        stat = path.stat()
        relocate_song(
            db,
            identity,
            new_path=song.path,
            normalized_path=song.normalized_path,
            file_size=stat.st_size,
            modified_time=int(stat.st_mtime * 1000),
            duration_seconds=song.duration_seconds,
        )
        return _Outcome("cleaned", removed=found.removed, renamed=bool(found.renamed))
    finally:
        release_claim(db, identity, worker_id)
