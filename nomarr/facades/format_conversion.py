"""Format conversion (Curate → Formats): plan, run and follow converting a library to one format.

The rules come from settings (``format_*`` keys). The dry run works from the
database alone; the job runs in the library pipeline. Songs whose source was
worse than the target carries are flagged for re-acquiring (a reason on the song
row, never in the file); this facade lists them by reason and lets a flag be dismissed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.conversion_record_comp import clear_reacquire
from nomarr.components.conversion.format_plan_comp import plan_conversion
from nomarr.components.conversion.format_policy_comp import FormatPolicy, parse_reacquire_kbps
from nomarr.helpers.config_schema import DynamicConfig
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.format_conversion_dto import ReacquireGroup, ReacquireSong
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dto.format_conversion_dto import FormatPlan
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.pipeline_svc import LibraryPipelineService

_DEFAULTS = DynamicConfig()
_MAX_WORKERS = 16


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
        get = self._config.get
        return FormatPolicy(
            target=str(get("format_target", _DEFAULTS.format_target)).strip().lower(),
            target_kbps=int(get("format_target_kbps", _DEFAULTS.format_target_kbps)),
            convert_lossless=bool(get("format_convert_lossless", _DEFAULTS.format_convert_lossless)),
            convert_lossy=bool(get("format_convert_lossy", _DEFAULTS.format_convert_lossy)),
            skip_lossy_below_kbps=max(0, int(get("format_skip_lossy_below_kbps", 0) or 0)),
            downmix_stereo=bool(get("format_downmix_stereo", _DEFAULTS.format_downmix_stereo)),
            reacquire_kbps=parse_reacquire_kbps(str(get("format_reacquire_kbps", _DEFAULTS.format_reacquire_kbps))),
            reacquire_cutoff_hz=max(0, round(float(get("format_reacquire_cutoff_khz", 19.0) or 0) * 1000)),
        )

    def plan(self, library: Library, folder: str | None = None) -> FormatPlan:
        """Dry run for *library* (or *folder* in it) under the current rules."""
        return plan_conversion(self._db, library, self.policy(), folder)

    def start(self, library: Library, folder: str | None = None) -> str:
        """Start converting *library* (or *folder* in it); returns the job's task id.

        Raises:
            ValueError: Invalid settings, or a conversion is already running.
            LibraryOperationConflict: The library is busy (scanning, writing tags).

        """
        workers = min(_MAX_WORKERS, max(1, int(self._config.get("format_workers", _DEFAULTS.format_workers) or 1)))
        return self._pipeline.start_format_conversion(library, self.policy(), folder=folder, workers=workers)

    def clean_tags(self, library: Library, folder: str | None = None) -> str:
        """Start removing other containers' fields (``major_brand``, ``iTunSMPB``…) from the files' tags.

        Raises:
            ValueError: A conversion or tag clean is already running.
            LibraryOperationConflict: The library is busy (scanning, writing tags).

        """
        return self._pipeline.start_container_tag_clean(library, folder=folder)

    def cancel(self, library: Library) -> bool:
        return self._pipeline.cancel_format_conversion(library)

    def status(self, library: Library) -> dict[str, Any]:
        return self._pipeline.get_format_conversion_status(library)

    def reacquire(self, limit: int = 500) -> list[ReacquireGroup]:
        """Songs flagged for re-acquiring, grouped by reason, largest group first."""
        by_reason: dict[str, ReacquireGroup] = {}
        for locator, reason, source, total in self._db.library.list_reacquire(limit):
            group = by_reason.setdefault(reason, ReacquireGroup(reason=reason, songs=[], total=total))
            song = self._reacquire_song(locator, source)
            if song is not None:
                group.songs.append(song)
        for group in by_reason.values():
            group.songs.sort(key=lambda s: s.path)
        return sorted(by_reason.values(), key=lambda g: -g.total)

    def _reacquire_song(self, locator: SongIdentity, source: str | None) -> ReacquireSong | None:
        song = self._db.library.get_song(locator)
        if song is None:
            return None
        tags = self._db.library.list_tags_for_song(locator)

        def first(name: str) -> str:
            return next((str(a.value) for a in tags if a.namespace == "default" and a.name == name), "")

        return ReacquireSong(
            file_id=encode_song_locator(locator),
            title=first("title"),
            artist=first("artist"),
            album=first("album"),
            path=song.path,
            source=source,
        )

    def dismiss_reacquire(self, song_token: str) -> bool:
        """Keep a flagged song as it is: take its flag off.

        Raises:
            ValueError: The token is malformed or names an unknown library.

        """
        payload = decode_song_locator(song_token)
        library = self._db.library.get_library_by_uuid(payload.library_uuid)
        if library is None:
            msg = f"Unknown library for song locator: {payload.library_uuid}"
            raise ValueError(msg)
        song = SongIdentity(
            library=LibraryIdentity(library_uuid=payload.library_uuid, name=library.name, root_path=library.root_path),
            normalized_path=payload.path,
        )
        return clear_reacquire(self._db, song)
