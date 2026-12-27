"""Convert a library's files to one format, and record what each was before.

Per song, in this order, so a failure at any step leaves the original in place:

1. Claim the song, so ML workers leave the file alone while it changes.
2. Skip a song whose tags have not been read from its file yet: what the database holds of
   them would replace the file's own. Probe the file, decide (convert or skip), and assess the source: its format
   and, the first time only, whether it is worth re-acquiring.
3. Encode into a temp file in the library's work folder (``work_dir_comp``), copy the cover art,
   write the song's ``nom:`` tags, curated fields and conversion note (what the file was made
   from: the song's first source record, or this assessment) into it, as the tag-write job
   would, in the new format's own style, and only then check the finished file: it decodes
   end to end, has the target codec and the original's length.
4. Put the file in place (same folder, new extension) and move the song's database record
   to the new path (tags, analysis and vectors stay on it). With a new name: rename the
   temp file in, move the record, then delete the original. With the original's own name
   (ALAC to AAC, both ``.m4a``): move the record first, with the temp file's size and
   modified time, and only then replace the original; if that replace fails the record
   is put back to the original's size, time and duration.
   Right before the original is replaced or deleted it is checked once more (modified time,
   size and inode, against the file step 2 started from): a file another program put there
   while the song was encoded or the database was updated is kept,
   the record is put back on it and the converted file is removed.
   Right before the original is deleted the converted file beside it is checked the same way: when
   another program removed or replaced it, the original stays and the record is put back. The
   clean-up deletes a converted file only while it is still the one put there.
5. Record the source and re-acquire reason on the song row, and mark the song
   written: the new file already holds its tags, so it needs no second write
   (unless its tags changed while it was converting).

Workers run steps 2-3 in parallel; claiming, renaming, the database move and
deleting the original happen on the job's thread, one song at a time.
"""

from __future__ import annotations

import contextlib
import logging
import os
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from nomarr.components.conversion.audio_probe_comp import ProbeError, ffmpeg_has_soxr, measure_cutoff_hz, probe_audio
from nomarr.components.conversion.conversion_record_comp import (
    conversion_source,
    lidarr_delivered_to_folder,
    record_conversion,
)
from nomarr.components.conversion.format_plan_comp import songs_in_scope, split_done
from nomarr.components.conversion.format_policy_comp import (
    decide,
    first_assessment_label,
    reacquire_reason_of_label,
    source_label,
    target_paths,
)
from nomarr.components.conversion.transcode_comp import TranscodeError, transcode
from nomarr.components.infrastructure.path_comp import build_library_path_from_db
from nomarr.components.library.file_changed_comp import file_identity, identity_of
from nomarr.components.library.library_song_mutation_comp import set_chromaprint
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.components.library.metadata_extraction_comp import compute_chromaprint_for_file
from nomarr.components.library.move_detection_comp import relocate_song, song_identity_for
from nomarr.components.library.work_dir_comp import temp_path_for
from nomarr.components.lidarr.lidarr_notice_comp import note_converted_file
from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.components.tagging.tag_write_plan_comp import filter_tags_for_mode, standard_changes, with_conversion_note
from nomarr.components.tagging.tagging_writer_comp import TagWriter
from nomarr.components.workers.worker_discovery_comp import claim_file, release_claim
from nomarr.helpers.constants.file_failure_text import UNEXPECTED_FAILURE_TEXT, UNREADABLE_FILE_TEXT
from nomarr.helpers.constants.file_states import (
    STATE_HYDRATED,
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dto.format_conversion_dto import ConversionFailure, ConversionResult
from nomarr.helpers.file_failure_helper import file_failure_text

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable, Sequence

    from nomarr.components.conversion.format_policy_comp import FormatPolicy, SourceAudio
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.helpers.dataclasses.tags_dataclass import Tags
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.helpers.tag_key_mapping import FileTagNames
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_TEMP_SUFFIX = ".nomarr-convert"  # non-audio name: watchers and scans ignore it
_MAX_LISTED_FAILURES = 200


@dataclass(frozen=True)
class _Item:
    song: Song
    identity: SongIdentity
    recorded_source: str | None  # the source record when claimed (the first assessment is never redone)
    assignments: tuple[SongTagAssignment, ...]  # the song's tags when claimed
    tags: Tags | None  # the nom: tags to write, for the library's write mode
    library_path: LibraryPath | None  # the original, to compare curated fields against; ``None``: not inside the root
    tags_read: bool  # the file's own tags are in the database, so ``assignments`` may be written back
    lidarr_delivered: bool = False  # Nomarr had the album in this folder downloaded, so this may be that copy


@dataclass(frozen=True)
class _Work:
    kind: Literal["ready", "skip", "fail", "not_started"]
    reason: str = ""
    source: str | None = None  # source to record (first assessment only)
    reacquire: str | None = None
    temp: Path | None = None
    dest: Path | None = None
    new_path: str = ""
    new_normalized: str = ""
    converted: SourceAudio | None = None
    seen: tuple[int, int, int] | None = None  # the original as it was before anything was read from it


def convert_library_format_workflow(
    db: Database,
    library: Library,
    policy: FormatPolicy,
    *,
    folder: str | None,
    stop_event: threading.Event,
    progress: Callable[..., None],
    workers: int,
    worker_id: str,
) -> ConversionResult:
    """Convert every song in *library* (or under *folder*) that *policy* says to convert."""
    in_scope = songs_in_scope(db, library, folder)
    # Songs an earlier run already converted are left out before any claim or probe, so
    # a restarted run starts where the last one stopped instead of walking the library.
    songs, done_before = split_done(db, library, in_scope, policy)
    result = ConversionResult(songs=len(in_scope))
    if done_before:
        reason = f"already {policy.target_format.label}"
        result.skipped += done_before
        result.skip_reasons[reason] = done_before
    workers = max(1, workers)
    soxr = ffmpeg_has_soxr()
    write_mode = library.file_write_mode
    file_names = load_file_tag_names(db)
    progress(total=len(songs), done=0, current=None)
    logger.info(
        "[convert] %s: %d songs to %s with %d workers (%d already done, left out)",
        library.name,
        len(songs),
        policy.target_label,
        workers,
        done_before,
    )

    pending = iter(songs)
    in_flight: dict[Future[_Work], _Item] = {}
    done = 0
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="nomarr-convert") as pool:
        while True:
            while len(in_flight) < workers * 2 and not stop_event.is_set():
                song = next(pending, None)
                if song is None:
                    break
                try:
                    item = _prepare(db, library, song, worker_id, write_mode, file_names)
                except Exception:  # one song's claim or read failing loses that song, not the job
                    logger.exception("[convert] Could not prepare %s", song.normalized_path)
                    _fail(result, song.normalized_path, UNEXPECTED_FAILURE_TEXT)
                    done += 1
                    continue
                if item is None:
                    result.busy += 1
                    done += 1
                    continue
                in_flight[pool.submit(_work, item, policy, soxr, Path(library.root_path), stop_event)] = item
            if not in_flight:
                break
            finished, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in finished:
                item = in_flight.pop(future)
                _finish(db, library, item, future, worker_id, result)
                if _was_not_started(future):
                    continue
                done += 1
                progress(
                    done=done,
                    current=item.song.normalized_path,
                    converted=result.converted,
                    skipped=result.skipped,
                    failed=result.failed,
                    flagged=result.flagged,
                )
    result.cancelled = stop_event.is_set()
    logger.info(
        "[convert] %s: converted %d, skipped %d, failed %d, busy %d, flagged %d%s",
        library.name,
        result.converted,
        result.skipped,
        result.failed,
        result.busy,
        result.flagged,
        " (cancelled)" if result.cancelled else "",
    )
    return result


def _prepare(
    db: Database,
    library: Library,
    song: Song,
    worker_id: str,
    write_mode: str,
    file_names: FileTagNames,
) -> _Item | None:
    """Claim one song for this job; ``None`` when another worker holds it."""
    identity = song_identity_for(library, song.normalized_path)
    if not claim_file(db, identity, worker_id):
        return None
    try:
        recorded_source = conversion_source(db, identity)
        lidarr_delivered = recorded_source is None and lidarr_delivered_to_folder(db, identity)
        tags_read = STATE_HYDRATED in db.app.song_state_membership(identity)  # before the tags themselves
        assignments = tuple(db.library.list_tags_for_song(identity))
        try:
            library_path = build_library_path_from_db(stored_path=song.path, db=db, library_id=library.name)
        except Exception:  # not provably inside the library root: the song is left alone
            library_path = None
    except Exception:
        release_claim(db, identity, worker_id)
        raise
    return _Item(
        song=song,
        identity=identity,
        recorded_source=recorded_source,
        assignments=assignments,
        tags=filter_tags_for_mode(assignments, file_names, write_mode),
        library_path=library_path if library_path is not None and library_path.is_valid() else None,
        tags_read=tags_read,
        lidarr_delivered=lidarr_delivered,
    )


def _was_not_started(future: Future[_Work]) -> bool:
    return future.exception() is None and future.result().kind == "not_started"


def _work(item: _Item, policy: FormatPolicy, soxr: bool, library_root: Path, stop_event: threading.Event) -> _Work:
    """File work for one song (worker thread): probe, assess, decide, encode into a temp file.

    A song still queued when the job is stopped is handed back untouched: the stop can come
    after it was submitted.
    """
    if stop_event.is_set():
        return _Work("not_started")
    song = item.song
    source_path = Path(song.path)
    if item.library_path is None:
        # The stored path no longer resolves inside the library root (a moved root, a folder link out of it).
        return _Work("fail", reason="the file is outside the library's folder")
    if not item.tags_read:
        return _Work("skip", reason="its tags have not been read yet")
    seen = _identity(source_path)  # before the check below, so a change in between shows later
    changed = _changed_on_disk(source_path, song)
    if changed == "missing":
        return _Work("fail", reason="missing on disk")
    if changed:
        return _Work("skip", reason=changed)
    try:
        audio = probe_audio(source_path)
    except ProbeError as exc:
        logger.warning("[convert] Could not read %s: %s", song.normalized_path, exc)
        return _Work("fail", reason=UNREADABLE_FILE_TEXT)

    source = reacquire = None
    if item.recorded_source is None:
        cutoff = measure_cutoff_hz(source_path, audio) if policy.reacquire_cutoff_hz else None
        source = first_assessment_label(source_label(audio, cutoff), policy, delivered=item.lidarr_delivered)
        reacquire = reacquire_reason_of_label(source, policy)

    decision = decide(audio, policy)
    if decision.action == "skip":
        return _Work("skip", reason=decision.reason, source=source, reacquire=reacquire)

    new_path, new_normalized = target_paths(song.path, song.normalized_path, policy)
    dest = Path(new_path)
    if dest != source_path and (dest.exists() or dest.is_symlink()):
        return _Work("skip", reason=f"{dest.name} already exists", source=source, reacquire=reacquire)
    try:
        temp = temp_path_for(library_root, dest, _TEMP_SUFFIX)
    except OSError as exc:
        logger.warning("[convert] Cannot prepare a temp file for %s: %s", song.normalized_path, exc)
        return _Work("fail", reason=file_failure_text(exc, "a temporary file could not be made"))
    try:
        standard = standard_changes(item.assignments, item.library_path)

        def write_tags(path: Path) -> None:
            # The new file says what it was made from: the song's first record, or this assessment's.
            tags = with_conversion_note(item.tags, item.recorded_source or source)
            TagWriter(overwrite=True).write_unplaced(path, tags, ext=dest.suffix.lstrip("."), standard=standard)

        converted = transcode(source_path, temp, audio, policy, soxr=soxr, finish=write_tags)
    except TranscodeError as exc:
        logger.warning("[convert] Could not convert %s: %s", song.normalized_path, exc)
        return _Work("fail", reason=exc.reason)
    except Exception:  # an unexpected error loses one song, not the job
        logger.exception("[convert] Unexpected error converting %s", song.normalized_path)
        with contextlib.suppress(OSError):
            temp.unlink()
        return _Work("fail", reason=UNEXPECTED_FAILURE_TEXT)
    return _Work(
        "ready",
        source=source,
        reacquire=reacquire,
        temp=temp,
        dest=dest,
        new_path=new_path,
        new_normalized=new_normalized,
        converted=converted,
        seen=seen,
    )


def _changed_on_disk(path: Path, song: Song) -> str | None:
    """Why the file no longer matches the database's record of it, or ``None`` when it does."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return "missing"
    except OSError as exc:
        logger.warning("[convert] Cannot read %s: %s", song.normalized_path, exc)
        return file_failure_text(exc, UNREADABLE_FILE_TEXT)
    if stat.st_size != song.file_size or int(stat.st_mtime * 1000) != song.modified_time:
        return "changed on disk since the last scan"
    return None


def _finish(
    db: Database, library: Library, item: _Item, future: Future[_Work], worker_id: str, result: ConversionResult
) -> None:
    """Database and rename work for one song (job thread), then release its claim."""
    identity = item.identity
    work: _Work | None = None
    try:
        work = future.result()
        if work.kind == "not_started":
            return
        if work.kind == "fail":
            _fail(result, item.song.normalized_path, work.reason)
            return
        if work.kind == "skip":
            result.skipped += 1
            result.skip_reasons[work.reason] = result.skip_reasons.get(work.reason, 0) + 1
            _record(db, identity, work, result)
            return
        identity = _install(db, library, item, work, result)
    except Exception:
        logger.exception("[convert] Failed to finish %s", item.song.normalized_path)
        _fail(result, item.song.normalized_path, UNEXPECTED_FAILURE_TEXT)
    finally:
        if work is not None and work.temp is not None:
            with contextlib.suppress(OSError):
                work.temp.unlink(missing_ok=True)
        release_claim(db, identity, worker_id)


def _install(db: Database, library: Library, item: _Item, work: _Work, result: ConversionResult) -> SongIdentity:
    """Put the converted file in place and move the song's record onto it. Returns the song's locator after."""
    assert work.temp is not None and work.dest is not None and work.converted is not None
    song = item.song
    source_path = Path(song.path)
    same_path = work.dest == source_path
    seen = work.seen
    if seen is None or _replaced(source_path, seen):
        _fail(result, song.normalized_path, "changed on disk during conversion; original kept")
        return item.identity
    # Installs run one at a time on this thread, but the workers check the destination in parallel:
    # a.mp3 and a.m4a both pass that check for a.opus. Check again here so the second never replaces
    # (and on a failed move deletes) the file the first one installed.
    if not same_path and (work.dest.exists() or work.dest.is_symlink()):
        reason = f"{work.dest.name} already exists"
        result.skipped += 1
        result.skip_reasons[reason] = result.skip_reasons.get(reason, 0) + 1
        return item.identity
    duration = work.converted.duration_seconds or song.duration_seconds
    # The record gets the size and modified time the temp file has (a rename keeps both), never those of
    # what lies at the path afterwards: that may be another program's file, which a scan must still notice.
    try:
        staged = work.temp.stat()
    except OSError as exc:
        logger.warning("[convert] Cannot read the converted file for %s: %s", song.normalized_path, exc)
        _fail(result, song.normalized_path, "the converted file could not be read; original kept")
        return item.identity
    if same_path:
        # The new file takes the original's name, so replacing it destroys the original. The record is
        # moved first; the original is replaced only once the database has taken that.
        if not _relocate(db, item.identity, work, staged.st_size, int(staged.st_mtime * 1000), duration):
            _fail(result, song.normalized_path, "database update failed; original kept")
            return item.identity
        if _replaced(source_path, seen):
            return _keep_changed_source(db, library, item, work, result)
        try:
            os.replace(work.temp, work.dest)
        except OSError as exc:
            logger.exception("[convert] Could not replace %s", song.normalized_path)
            back = _put_record_back(db, library, item, work)
            put_in_place = file_failure_text(exc, "the converted file could not be put in place")
            reason = f"{put_in_place}; original kept"
            if not back:
                # The record still holds the new file's size and time; the next scan sees the file differs and reads it again.
                reason += "; the database could not be put back, scan the library"
            _fail(result, song.normalized_path, reason)
            return item.identity
    else:
        os.replace(work.temp, work.dest)
        placed = identity_of(staged)
        if not _relocate(db, item.identity, work, staged.st_size, int(staged.st_mtime * 1000), duration):
            left = _remove_converted(work, placed)
            _fail(result, song.normalized_path, f"database update failed; original kept{left}")
            return item.identity
        if _replaced(source_path, seen):
            return _keep_changed_source(db, library, item, work, result, placed)
        # Last, right before the delete: without the converted file the original is the only copy.
        if _replaced(work.dest, placed):
            reason = "another program changed or removed the converted file; original kept"
            return _back_out(db, library, item, work, result, placed, reason)

    new_identity = song_identity_for(library, work.new_normalized)
    if not same_path:
        try:
            source_path.unlink()
        except OSError as exc:
            logger.warning("[convert] Could not delete the original %s: %s", song.normalized_path, exc)
            reason = file_failure_text(exc, "see the Nomarr log")
            _fail(result, song.normalized_path, f"converted, but the original could not be deleted ({reason})")
    _fsync_dir(work.dest.parent)
    result.converted += 1
    note_converted_file(db, work.new_path)  # Lidarr rescans the folder it manages; a no-op when it is off
    result.bytes_before += song.file_size
    result.bytes_after += staged.st_size
    _refresh_chromaprint(db, library, new_identity, work.new_path)
    _record(db, new_identity, work, result)
    _mark_written(db, new_identity, item)
    return new_identity


def _relocate(
    db: Database, identity: SongIdentity, work: _Work, size: int, mtime_ms: int, duration: float | None
) -> bool:
    """Point the song's record at ``work.new_path`` with this file state; False when it did not commit."""
    return _move_record(db, identity, work.new_path, work.new_normalized, size, mtime_ms, duration)


def _put_record_back(db: Database, library: Library, item: _Item, work: _Work) -> bool:
    """Point the record, now at ``work.new_path``, at the original path with the file state the song had."""
    song = item.song
    return _move_record(
        db,
        song_identity_for(library, work.new_normalized),
        song.path,
        song.normalized_path,
        song.file_size,
        song.modified_time,
        song.duration_seconds,
    )


def _move_record(
    db: Database,
    identity: SongIdentity,
    new_path: str,
    normalized_path: str,
    size: int,
    mtime_ms: int,
    duration: float | None,
) -> bool:
    try:
        return relocate_song(
            db,
            identity,
            new_path=new_path,
            normalized_path=normalized_path,
            file_size=size,
            modified_time=mtime_ms,
            duration_seconds=duration,
        )
    except Exception:
        logger.exception("[convert] Database move failed for %s", normalized_path)
        return False


def _identity(path: Path) -> tuple[int, int, int] | None:
    try:
        return file_identity(path)
    except OSError:
        return None


def _replaced(path: Path, seen: tuple[int, int, int]) -> bool:
    """Whether the file is gone or no longer the one that was seen (modified time, size, inode)."""
    return _identity(path) != seen


def _keep_changed_source(
    db: Database,
    library: Library,
    item: _Item,
    work: _Work,
    result: ConversionResult,
    placed: tuple[int, int, int] | None = None,
) -> SongIdentity:
    """The original changed while the record moved: keep what is on disk and fail the song."""
    reason = "changed on disk during conversion; the file on disk was kept"
    return _back_out(db, library, item, work, result, placed, reason)


def _back_out(
    db: Database,
    library: Library,
    item: _Item,
    work: _Work,
    result: ConversionResult,
    placed: tuple[int, int, int] | None,
    reason: str,
) -> SongIdentity:
    """Undo a conversion whose record has moved, and fail the song with *reason*.

    The record goes back to the original path with its old state, so the next scan sees a
    file that differs as a changed one. *placed* is the converted file put at its own path
    (``None``: it has the original's name and was never put there); it is removed only once
    the record is back; if the record cannot be put back, both files stay. Returns the
    song's locator after.
    """
    back = _put_record_back(db, library, item, work)
    if not back:
        reason += "; the database could not be put back, scan the library"
    elif placed is not None:
        reason += _remove_converted(work, placed)
    _fail(result, item.song.normalized_path, reason)
    if back:
        return item.identity
    return song_identity_for(library, work.new_normalized)


def _remove_converted(work: _Work, placed: tuple[int, int, int]) -> str:
    """Delete the converted file put at ``work.dest``, unless another program's file is there now.

    Returns what to add to the failure's reason: empty, or that the file could not be removed.
    """
    assert work.dest is not None
    if _replaced(work.dest, placed):
        return ""
    try:
        work.dest.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("[convert] Could not remove the converted file %s: %s", work.new_normalized, exc)
        return "; the converted file could not be removed"
    return ""


def _record(db: Database, identity: SongIdentity, work: _Work, result: ConversionResult) -> None:
    """Store a first assessment (source and re-acquire reason) on the song row."""
    if work.source is not None:
        record_conversion(db, identity, source=work.source, reacquire=work.reacquire)
        result.recorded += 1
        if work.reacquire:
            result.flagged += 1


def _tag_set(assignments: Sequence[SongTagAssignment]) -> set[tuple[str | None, str, str]]:
    return {(a.namespace, a.name, str(a.value)) for a in assignments}


def _mark_written(db: Database, song: SongIdentity, item: _Item) -> None:
    """The new file holds the song's tags: mark it written, as the tag-write job does after a write.

    If its tags changed while it was converting (a Curate edit), the file holds the old ones:
    queue a write instead.
    """
    if _tag_set(db.library.list_tags_for_song(song)) == _tag_set(item.assignments):
        transition_song_state(db, [song], STATE_NOT_WRITTEN, STATE_WRITTEN)
        if STATE_TAGS_NOT_FRESH in db.app.song_state_membership(song):
            transition_song_state(db, [song], STATE_TAGS_NOT_FRESH, STATE_TAGS_CURRENT)
        return
    transition_song_state(db, [song], STATE_WRITTEN, STATE_NOT_WRITTEN)
    if STATE_TAGS_CURRENT in db.app.song_state_membership(song):
        transition_song_state(db, [song], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)


def _refresh_chromaprint(db: Database, library: Library, song: SongIdentity, path: str) -> None:
    """Fingerprint the new file so a later move of it is still recognised (best effort)."""
    try:
        library_path = build_library_path_from_db(stored_path=path, db=db, library_id=library.name)
        if library_path.is_valid():
            set_chromaprint(db, song, compute_chromaprint_for_file(library_path))
    except Exception as exc:  # Essentia is container-only; a missing fingerprint only weakens move detection
        logger.debug("[convert] No fingerprint for %s: %s", path, exc)


def _fsync_dir(directory: Path) -> None:
    with contextlib.suppress(OSError):
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _fail(result: ConversionResult, path: str, reason: str) -> None:
    logger.warning("[convert] Failed %s: %s", path, reason)
    result.failed += 1
    if len(result.failures) < _MAX_LISTED_FAILURES:
        result.failures.append(ConversionFailure(path=path, reason=reason))
