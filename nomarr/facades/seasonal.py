"""Seasonal songs: which songs belong to Christmas, Halloween and so on, and the seasons' dates.

Seasonal songs are kept out of the everyday mixes; a toggle per holiday says whether its songs stay in the
everyday pool. A song counts as seasonal only when it is confirmed; evidence (a genre tag, a list of
well-known songs, a word in the title or album) produces suggestions the user reviews first (Curate >
Seasonal). Generators read the confirmed set through ``db.seasonal`` and the vector search's
``SeasonalFilter``; they never read suggestions.
"""

from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import TYPE_CHECKING, Literal

from nomarr.components.seasonal.season_evidence_comp import (
    EVIDENCE_TAGS,
    sound_suggestions,
    tag_and_text_suggestions,
)
from nomarr.helpers.constants.seasons import (
    DEFAULT_SEASON_WINDOWS,
    MARK_CONFIRMED,
    MARK_REJECTED,
    MARK_SUGGESTED,
    SEASON_LABELS,
    SEASONAL_BULK_MAX,
    SEASONAL_MARK_MAX,
    SEASONS,
    SOURCE_USER,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.seasonal_dto import (
    DecisionCounts,
    SeasonalPage,
    SeasonalScanResult,
    SeasonalSong,
    SeasonInfo,
    SeasonOverview,
    SourceCount,
)
from nomarr.helpers.season_windows_helper import season_windows_or_default
from nomarr.helpers.song_locator_codec import SongLocatorFormatError, decode_song_locator, encode_song_locator
from nomarr.helpers.time_helper import format_wall_timestamp_local, now_ms

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.season_dataclass import SeasonSuggestion
    from nomarr.helpers.season_windows_helper import SeasonWindow
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService

logger = logging.getLogger(__name__)

Decision = Literal["mark", "confirm", "reject", "suggest", "clear"]


class SeasonalScanRunningError(RuntimeError):
    """A scan for seasonal evidence is already running."""


class SeasonalFacade:
    """Marks songs for seasons, reviews suggestions and reports the seasons' dates."""

    def __init__(self, db: Database, config_service: ConfigService) -> None:
        self._db = db
        self._config = config_service
        self._scan_lock = threading.Lock()

    # ── dates ────────────────────────────────────────────────────

    def windows(self) -> dict[str, SeasonWindow]:
        """Every season's window from the ``seasonal_windows`` setting (defaults where it is unreadable)."""
        return season_windows_or_default(str(self._config.get("seasonal_windows", DEFAULT_SEASON_WINDOWS)))

    def seasons(self, today: dt.date | None = None) -> list[SeasonInfo]:
        """Each season with its dates, whether it is in season today and its confirmed songs."""
        day = today or dt.date.fromisoformat(format_wall_timestamp_local(now_ms(), "%Y-%m-%d"))
        confirmed = self._confirmed_counts()
        windows = self.windows()
        out: list[SeasonInfo] = []
        for season in SEASONS:
            window = windows[season]
            in_season = window.contains(day)
            out.append(
                SeasonInfo(
                    season=season,
                    label=SEASON_LABELS[season],
                    start=window.start_text(),
                    end=window.end_text(),
                    in_season=in_season,
                    days_until_start=0 if in_season else (window.next_start(day) - day).days,
                    songs=confirmed.get(season, 0),
                )
            )
        return out

    def _confirmed_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entry in self._db.seasonal.count_marks():
            if entry.status == MARK_CONFIRMED:
                counts[entry.season] = counts.get(entry.season, 0) + entry.songs
        return counts

    # ── readings ─────────────────────────────────────────────────

    def overview(self) -> list[SeasonOverview]:
        """What is marked for every season, by status and source."""
        entries = self._db.seasonal.count_marks()
        out: list[SeasonOverview] = []
        for season in SEASONS:
            mine = [e for e in entries if e.season == season]

            def sources(status: str, season_entries: Sequence = mine) -> list[SourceCount]:
                return [
                    SourceCount(source=e.source, songs=e.songs)
                    for e in sorted(season_entries, key=lambda e: e.source)
                    if e.status == status
                ]

            out.append(
                SeasonOverview(
                    season=season,
                    label=SEASON_LABELS[season],
                    confirmed=sources(MARK_CONFIRMED),
                    suggested=sources(MARK_SUGGESTED),
                    rejected=sum(e.songs for e in mine if e.status == MARK_REJECTED),
                )
            )
        return out

    def list_songs(
        self, *, status: str, season: str | None, source: str | None, limit: int, offset: int = 0
    ) -> SeasonalPage:
        """One page of songs holding *status*, strongest evidence first."""
        total, marks = self._db.seasonal.list_marks(
            status=status, season=season, source=source, limit=limit, offset=offset
        )
        return SeasonalPage(
            total=total,
            songs=[
                SeasonalSong(
                    file_id=encode_song_locator(m.song),
                    season=m.season,
                    status=m.status,
                    source=m.source,
                    reason=m.reason,
                    score=round(m.score, 3) if m.score is not None else None,
                    title=m.title,
                    artist=m.artist,
                    album=m.album,
                    path=m.path,
                )
                for m in marks
            ],
        )

    # ── decisions ────────────────────────────────────────────────

    def decide(self, song_ids: Sequence[str], decision: Decision, season: str | None = None) -> DecisionCounts:
        """Apply a person's decision to songs given by locator token.

        ``mark`` confirms songs for *season* on the person's own word; ``confirm`` accepts suggestions;
        ``reject`` says a suggestion (or a confirmed mark) is wrong and is remembered; ``suggest`` puts
        songs back to review; ``clear`` forgets the mark.

        Raises:
            ValueError: unknown season, a ``mark`` without one, or more songs than one request may carry.

        """
        requested = list(dict.fromkeys(song_ids))
        if len(requested) > SEASONAL_BULK_MAX:
            msg = f"At most {SEASONAL_BULK_MAX} songs per request."
            raise ValueError(msg)
        songs = self._songs(requested)
        if decision == "mark":
            if season not in SEASONS:
                msg = f"Unknown season {season!r}; expected one of {', '.join(SEASONS)}."
                raise ValueError(msg)
            if len(songs) > SEASONAL_MARK_MAX:
                msg = f"At most {SEASONAL_MARK_MAX} songs per mark."
                raise ValueError(msg)
            changed = self._db.seasonal.set_marks(songs, season=season, status=MARK_CONFIRMED, source=SOURCE_USER)
        elif decision == "confirm":
            changed = self._db.seasonal.change_status(
                songs, status=MARK_CONFIRMED, from_statuses=(MARK_SUGGESTED, MARK_REJECTED)
            )
        elif decision == "reject":
            changed = self._db.seasonal.change_status(
                songs, status=MARK_REJECTED, from_statuses=(MARK_SUGGESTED, MARK_CONFIRMED)
            )
        elif decision == "suggest":
            changed = self._db.seasonal.change_status(
                songs, status=MARK_SUGGESTED, from_statuses=(MARK_CONFIRMED, MARK_REJECTED)
            )
        else:
            changed = self._db.seasonal.set_marks(songs, season=None, status=None, source=None)
        return DecisionCounts(changed_songs=changed, unchanged_songs=len(requested) - changed)

    def confirm_all(self, season: str, source: str | None) -> int:
        """Accept every suggestion for *season* (from *source* when given); returns how many songs were marked."""
        confirmed = 0
        while True:
            # Confirmed songs leave the suggested list, so the first page is always the next batch.
            _total, marks = self._db.seasonal.list_marks(
                status=MARK_SUGGESTED, season=season, source=source, limit=SEASONAL_BULK_MAX
            )
            if not marks:
                return confirmed
            changed = self._db.seasonal.change_status(
                [m.song for m in marks], status=MARK_CONFIRMED, from_statuses=(MARK_SUGGESTED,)
            )
            confirmed += changed
            if changed == 0 or len(marks) < SEASONAL_BULK_MAX:
                return confirmed

    def _songs(self, tokens: Sequence[str]) -> list[SongIdentity]:
        songs: list[SongIdentity] = []
        for token in tokens:
            try:
                payload = decode_song_locator(token)
            except SongLocatorFormatError:
                continue
            songs.append(
                SongIdentity(library=LibraryIdentity(library_uuid=payload.library_uuid), normalized_path=payload.path)
            )
        return songs

    # ── evidence ─────────────────────────────────────────────────

    def scan(self) -> SeasonalScanResult:
        """Look for evidence and make it the list of suggestions (marked songs keep their marks).

        Reads every song's genre, title and album tags; with enough songs marked for a season, adds the
        songs nearest to them in sound. A new scan replaces the earlier suggestions.

        Raises:
            SeasonalScanRunningError: a scan is already running.

        """
        if not self._scan_lock.acquire(blocking=False):
            msg = "A seasonal scan is already running."
            raise SeasonalScanRunningError(msg)
        try:
            values = self._db.library.list_tag_values_by_song(EVIDENCE_TAGS)
            found = tag_and_text_suggestions(values)
            sound, note = self._sound(found)
            stored = self._db.seasonal.replace_suggestions([*found, *sound])
            logger.info(
                "[seasonal] scan read %d songs: %d tag/text, %d sound suggestions, %d stored",
                len(values),
                len(found),
                len(sound),
                stored,
            )
            return SeasonalScanResult(songs_read=len(values), suggested=self.overview(), sound_note=note)
        finally:
            self._scan_lock.release()

    def _sound(self, found: Sequence[SeasonSuggestion]) -> tuple[list[SeasonSuggestion], str]:
        """Sound-alike suggestions per season, leaving out songs the tag and text evidence already named."""
        backbone = str(self._config.get("pp_backbone_id", "effnet"))
        if self._db.ml.embedding_counts(backbone).cold_count == 0:
            return [], "Sound similarity needs analysed songs; none have a stored sound fingerprint yet."
        named = {s.song for s in found}
        out: list[SeasonSuggestion] = []
        short: list[str] = []
        for season in SEASONS:
            marked = self._db.seasonal.list_confirmed(season)
            suggestions = sound_suggestions(self._db, season=season, marked=list(marked), backbone_id=backbone)
            if not suggestions and marked:
                short.append(SEASON_LABELS[season])
            out.extend(s for s in suggestions if s.song not in named)
        note = f"Too few songs are marked yet for sound similarity: {', '.join(short)}." if short else ""
        return out, note
