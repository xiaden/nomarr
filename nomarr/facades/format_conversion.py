"""Format conversion (Curate → Formats): plan, run and follow converting a library to one format.

The rules come from settings (``format_*`` keys). The dry run works from the
database alone; the job runs in the library pipeline. Songs whose source was
worse than the target carries are flagged for re-acquiring (a reason on the song
row, worked out from the song's source record and the rules); this facade lists them by reason and album,
lets a flag be dismissed (alone or with its album: the source record is marked, and the file's conversion note
with it), and recomputes every flag when a rule changes.
"""

from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.conversion_record_comp import (
    count_left_out,
    dismiss,
    dismiss_album,
    refresh_reacquire,
)
from nomarr.components.conversion.format_plan_comp import plan_conversion
from nomarr.components.conversion.format_policy_comp import visible_label
from nomarr.components.conversion.format_settings_comp import policy_from_settings
from nomarr.helpers.config_schema import DynamicConfig
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.format_conversion_dto import ReacquireAlbum, ReacquireGroup, ReacquireSong
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator

if TYPE_CHECKING:
    from collections.abc import Iterable

    from nomarr.components.conversion.format_policy_comp import FormatPolicy
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dto.format_conversion_dto import FlaggedSong, FormatPlan
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.pipeline_svc import LibraryPipelineService

_DEFAULTS = DynamicConfig()
_MAX_WORKERS = 16


def _refuse_when_files_are_off_limits(library: Library) -> None:
    """Raise ValueError for a library set not to change files: conversion replaces and deletes them."""
    if library.file_write_mode == "none":
        msg = f"Library {library.name!r} is set not to change files, so Nomarr will not rewrite or delete its files"
        raise ValueError(msg)


class FormatConversionFacade:
    """Curate's format conversion: settings → policy, dry run, job control, re-acquire list."""

    def __init__(self, db: Database, pipeline: LibraryPipelineService, config_service: ConfigService) -> None:
        self._db = db
        self._pipeline = pipeline
        self._config = config_service

    def policy(self) -> FormatPolicy:
        """The conversion rules as currently set.

        Raises:
            ValueError: A setting is invalid (unknown target, bitrate out of range,
                unreadable re-acquire bars).

        """
        return policy_from_settings(self._config.get)

    def check_rule(self, key: str, value: Any) -> None:
        """Check that the rules are still valid with setting *key* at *value*, before it is saved.

        Raises:
            ValueError: They would not be; the message says why.

        """
        policy_from_settings(lambda name, default: value if name == key else self._config.get(name, default))

    def refresh_reacquire(self) -> int:
        """Recompute every song's re-acquire flag under the rules as set now; returns the songs changed.

        Raises:
            ValueError: A setting is invalid; the flags are left as they are.

        """
        return refresh_reacquire(self._db, self.policy())

    def plan(self, library: Library, folder: str | None = None) -> FormatPlan:
        """Dry run for *library* (or *folder* in it) under the current rules."""
        return plan_conversion(self._db, library, self.policy(), folder)

    def start(self, library: Library, folder: str | None = None) -> str:
        """Start converting *library* (or *folder* in it); returns the job's task id.

        Raises:
            ValueError: Invalid settings, a conversion is already running, or the library
                is set not to change files.
            LibraryOperationConflict: The library is busy (scanning, writing tags).

        """
        _refuse_when_files_are_off_limits(library)
        workers = min(_MAX_WORKERS, max(1, int(self._config.get("format_workers", _DEFAULTS.format_workers) or 1)))
        return self._pipeline.start_format_conversion(library, self.policy(), folder=folder, workers=workers)

    def clean_tags(self, library: Library, folder: str | None = None) -> str:
        """Start removing other containers' fields (``major_brand``, ``iTunSMPB``…) from the files' tags.

        Raises:
            ValueError: A conversion or tag clean is already running, or the library is
                set not to change files.
            LibraryOperationConflict: The library is busy (scanning, writing tags).

        """
        _refuse_when_files_are_off_limits(library)
        return self._pipeline.start_container_tag_clean(library, folder=folder)

    def cancel(self, library: Library) -> bool:
        return self._pipeline.cancel_format_conversion(library)

    def status(self, library: Library) -> dict[str, Any]:
        return self._pipeline.get_format_conversion_status(library)

    def reacquire(
        self, limit: int = 500, *, offset: int = 0, reason: str | None = None, search: str = ""
    ) -> list[ReacquireGroup]:
        """Songs flagged for re-acquiring, by album within each reason, the reason with most albums first.

        An album is the folder its files lie in. Each group holds the *limit* albums after the first
        *offset* by folder, so a group of any size can be paged through; *reason* narrows to one
        group, *search* to songs holding every word of it in their path, title, artist or album.
        """
        groups: dict[str, ReacquireGroup] = {}
        folders: dict[tuple[str, str, str], list[FlaggedSong]] = {}
        for row in self._db.library.list_reacquire(limit, offset=offset, reason=reason, search=search):
            groups.setdefault(
                row.reason,
                ReacquireGroup(
                    reason=row.reason,
                    albums=[],
                    total_albums=row.total_albums,
                    total_songs=row.total_songs,
                    sendable_albums=row.sendable_albums,
                    sendable_songs=row.sendable_songs,
                ),
            )
            folders.setdefault((row.reason, row.song.library.library_uuid, row.folder), []).append(row)
        for (flag, library_uuid, folder), rows in folders.items():
            groups[flag].albums.append(
                ReacquireAlbum(
                    album_id=encode_song_locator(rows[0].song),
                    folder_key=f"{library_uuid}:{folder}",
                    name=_most_common(r.album for r in rows) or PurePosixPath(folder).name,
                    artist=_most_common(r.artist for r in rows),
                    songs=[
                        ReacquireSong(
                            file_id=encode_song_locator(r.song),
                            title=r.title,
                            artist=r.artist,
                            album=r.album,
                            path=r.path,
                            source=visible_label(r.source) if r.source is not None else None,
                            outcome=r.outcome,
                            detail=r.detail,
                        )
                        for r in rows
                    ],
                )
            )
        return sorted(groups.values(), key=lambda g: (-g.total_albums, g.reason))

    def left_out_songs(self) -> int:
        """Songs the list leaves out as having no better copy; zero when the setting is off or the rules are invalid."""
        try:
            return count_left_out(self._db, self.policy())
        except ValueError:
            return 0

    def dismiss_reacquire(self, song_token: str) -> int:
        """Keep a flagged song as it is: dismiss it; returns the songs changed (1, or 0 when it had no flag).

        Raises:
            ValueError: The token is malformed or names an unknown library.

        """
        return dismiss(self._db, self._song_identity(song_token))

    def dismiss_reacquire_album(self, song_token: str) -> int:
        """Keep a flagged album as it is: dismiss every flagged song in the folder of the named song.

        Returns the songs changed. The named song need not be flagged itself.

        Raises:
            ValueError: The token is malformed or names an unknown library.

        """
        return dismiss_album(self._db, self._song_identity(song_token))

    def _song_identity(self, song_token: str) -> SongIdentity:
        payload = decode_song_locator(song_token)
        library = self._db.library.get_library_by_uuid(payload.library_uuid)
        if library is None:
            msg = f"Unknown library for song locator: {payload.library_uuid}"
            raise ValueError(msg)
        return SongIdentity(
            library=LibraryIdentity(library_uuid=payload.library_uuid, name=library.name, root_path=library.root_path),
            normalized_path=payload.path,
        )


def _most_common(values: Iterable[str]) -> str:
    """The value most songs share, the smallest on a tie; empty when none has one."""
    counts = Counter(v for v in values if v)
    return min(counts, key=lambda v: (-counts[v], v)) if counts else ""
