"""Dry run of a format conversion, from what the database already knows about each file.

No file is opened: the source format comes from the extension and the bitrate
from size over duration, so a whole library plans in well under a second. The
job itself probes every file before deciding anything.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from nomarr.components.conversion.format_policy_comp import (
    Decision,
    decide,
    estimate_source,
    projected_size,
    reacquire_reason,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.helpers.dto.format_conversion_dto import FormatPlan, PlanFile, PlanSourceGroup

if TYPE_CHECKING:
    from nomarr.components.conversion.format_policy_comp import FormatPolicy
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.persistence.db import Database

_FILE_LIMIT = 500


def songs_in_scope(db: Database, library: Library, folder: str | None) -> list[Song]:
    """A library's songs, or those under one library-relative *folder*, in path order.

    Songs come without their stored chromaprint, which is never read from the
    database: no format job uses it, and across a whole library (~1.7 KB each)
    it was most of what a job held for its whole run.
    """
    prefix = _folder_prefix(folder)
    songs = [
        song
        for song in db.library.list_songs(_identity(library), with_chromaprint=False)
        if _in_folder(song.normalized_path, prefix)
    ]
    return sorted(songs, key=lambda s: s.normalized_path)


def split_done(db: Database, library: Library, songs: list[Song], policy: FormatPolicy) -> tuple[list[Song], int]:
    """``(songs still to look at, how many are already done)``, without opening any file.

    Done means the file is already in the target format (its extension, and the codec
    the extension implies) and the song has a conversion record, which every song a
    job converts gets. A target-format file never assessed is still looked at once.
    When the target is AAC, a song recorded as ALAC is looked at again: both lie in
    ``.m4a`` files and the record names the source, so it cannot tell an ALAC file that
    was left as it was from one that became AAC.
    """
    target = policy.target_format
    assessed = db.library.list_assessed_sources(_identity(library))
    todo: list[Song] = []
    for song in songs:
        in_target = (
            PurePosixPath(song.normalized_path).suffix.lower() == target.extension
            and estimate_source(song.normalized_path, song.file_size, song.duration_seconds).codec == target.codec
        )
        recorded = assessed.get(song.normalized_path)
        maybe_alac = target.codec == "aac" and recorded is not None and recorded.startswith("alac")
        if not (in_target and recorded is not None and not maybe_alac):
            todo.append(song)
    return todo, len(songs) - len(todo)


def _identity(library: Library) -> LibraryIdentity:
    if library.library_uuid is None:
        raise ValueError(f"Library {library.name!r} has no library_uuid")
    return LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)


def _folder_prefix(folder: str | None) -> str:
    return (folder or "").strip().strip("/")


def _in_folder(normalized_path: str, prefix: str) -> bool:
    return not prefix or normalized_path == prefix or normalized_path.startswith(prefix + "/")


def _sizes_in_scope(db: Database, library: Library, folder: str | None) -> list[tuple[str, int, float | None]]:
    """``(normalized_path, file_size, duration_seconds)`` of the songs :func:`songs_in_scope` returns, same order."""
    prefix = _folder_prefix(folder)
    sizes = [row for row in db.library.list_song_sizes(_identity(library)) if _in_folder(row[0], prefix)]
    return sorted(sizes, key=lambda row: row[0])


def plan_conversion(db: Database, library: Library, policy: FormatPolicy, folder: str | None) -> FormatPlan:
    """What converting *library* (or *folder* in it) under *policy* would do."""
    groups: dict[tuple[str, str, str], dict[str, int | bool]] = {}
    files: list[PlanFile] = []
    convert = bytes_now = bytes_after = flagged = 0
    # decide() and reacquire_reason() read only the codec and bitrate, which repeat a lot.
    verdicts: dict[tuple[str, int | None], tuple[Decision, str | None]] = {}
    sizes = _sizes_in_scope(db, library, folder)
    for normalized_path, file_size, duration_seconds in sizes:
        source = estimate_source(normalized_path, file_size, duration_seconds)
        key = (source.codec, source.bitrate_kbps)
        verdict = verdicts.get(key)
        if verdict is None:
            verdict = verdicts[key] = (decide(source, policy), reacquire_reason(source, None, policy))
        decision, reason = verdict
        after = projected_size(source, file_size, policy) if decision.action == "convert" else file_size
        family = source.family or "unknown"
        group = groups.setdefault(
            (family, decision.action, decision.reason),
            {"lossless": source.lossless, "songs": 0, "now": 0, "after": 0, "reacquire": 0},
        )
        group["songs"] = int(group["songs"]) + 1
        group["now"] = int(group["now"]) + file_size
        group["after"] = int(group["after"]) + after
        if reason:
            group["reacquire"] = int(group["reacquire"]) + 1
            flagged += 1
        if decision.action == "convert":
            convert += 1
            bytes_now += file_size
            bytes_after += after
            if len(files) < _FILE_LIMIT:
                files.append(
                    PlanFile(
                        path=normalized_path,
                        source=family,
                        estimated_kbps=source.bitrate_kbps,
                        bytes_now=file_size,
                        bytes_after=after,
                        reacquire=reason,
                    )
                )
    plan_groups = [
        PlanSourceGroup(
            source=family,
            lossless=bool(values["lossless"]),
            action=action,
            reason=reason,
            songs=int(values["songs"]),
            bytes_now=int(values["now"]),
            bytes_after=int(values["after"]),
            reacquire=int(values["reacquire"]),
        )
        for (family, action, reason), values in groups.items()
    ]
    plan_groups.sort(key=lambda g: (g.action != "convert", -g.songs))
    return FormatPlan(
        target=policy.target_label,
        songs=len(sizes),
        convert=convert,
        skip=len(sizes) - convert,
        bytes_now=bytes_now,
        bytes_after=bytes_after,
        reacquire=flagged,
        groups=plan_groups,
        files=files,
        files_truncated=convert > len(files),
    )
