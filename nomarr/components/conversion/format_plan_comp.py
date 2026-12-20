"""Dry run of a format conversion, from what the database already knows about each file.

No file is opened: the source format comes from the extension and the bitrate
from size over duration, so a whole library plans in well under a second. The
job itself probes every file before deciding anything.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.conversion.format_policy_comp import (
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
    if library.library_uuid is None:
        raise ValueError(f"Library {library.name!r} has no library_uuid")
    identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
    prefix = (folder or "").strip().strip("/")
    songs = [
        song
        for song in db.library.list_songs(identity, with_chromaprint=False)
        if not prefix or song.normalized_path == prefix or song.normalized_path.startswith(prefix + "/")
    ]
    return sorted(songs, key=lambda s: s.normalized_path)


def plan_conversion(db: Database, library: Library, policy: FormatPolicy, folder: str | None) -> FormatPlan:
    """What converting *library* (or *folder* in it) under *policy* would do."""
    songs = songs_in_scope(db, library, folder)
    groups: dict[tuple[str, str, str], dict[str, int | bool]] = {}
    files: list[PlanFile] = []
    convert = bytes_now = bytes_after = flagged = 0
    for song in songs:
        source = estimate_source(song.normalized_path, song.file_size, song.duration_seconds)
        decision = decide(source, policy)
        reason = reacquire_reason(source, None, policy)
        after = projected_size(source, song.file_size, policy) if decision.action == "convert" else song.file_size
        family = source.family or "unknown"
        group = groups.setdefault(
            (family, decision.action, decision.reason),
            {"lossless": source.lossless, "songs": 0, "now": 0, "after": 0, "reacquire": 0},
        )
        group["songs"] = int(group["songs"]) + 1
        group["now"] = int(group["now"]) + song.file_size
        group["after"] = int(group["after"]) + after
        if reason:
            group["reacquire"] = int(group["reacquire"]) + 1
            flagged += 1
        if decision.action == "convert":
            convert += 1
            bytes_now += song.file_size
            bytes_after += after
            if len(files) < _FILE_LIMIT:
                files.append(
                    PlanFile(
                        path=song.normalized_path,
                        source=family,
                        estimated_kbps=source.bitrate_kbps,
                        bytes_now=song.file_size,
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
        songs=len(songs),
        convert=convert,
        skip=len(songs) - convert,
        bytes_now=bytes_now,
        bytes_after=bytes_after,
        reacquire=flagged,
        groups=plan_groups,
        files=files,
        files_truncated=convert > len(files),
    )
