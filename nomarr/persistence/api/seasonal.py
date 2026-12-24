"""Season-mark intents (``db.seasonal``): which songs belong to a season, by song locator.

Songs are addressed by their natural ``SongIdentity``; storage ids stay inside persistence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.dataclasses.season_dataclass import SeasonCount, SeasonMark
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from nomarr.helpers.dataclasses.season_dataclass import SeasonSuggestion
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.seasonal_repo import SeasonalRepository


class SeasonalDb:
    """Persistence intents for songs' season marks."""

    def __init__(self, seasonal_repo: SeasonalRepository, library_repo: LibraryRepository) -> None:
        self._repo = seasonal_repo
        self._libraries = library_repo

    def _identities(self) -> dict[int, LibraryIdentity]:
        return {
            int(row["id"]): LibraryIdentity(library_uuid=row["library_uuid"], name=row["name"], root_path=row["path"])
            for row in self._libraries.list_libraries()
        }

    def _keys(self, songs: Sequence[SongIdentity]) -> list[tuple[int, str]]:
        ids = self._libraries.get_library_ids_by_uuids(list({s.library.library_uuid for s in songs}))
        return [(ids[s.library.library_uuid], s.normalized_path) for s in songs if s.library.library_uuid in ids]

    def list_marks(
        self, *, status: str, season: str | None = None, source: str | None = None, limit: int, offset: int = 0
    ) -> tuple[int, list[SeasonMark]]:
        """One page of songs holding *status*, strongest evidence first, with the total."""
        libraries = self._identities()
        total, rows = self._repo.list_marks(season=season, status=status, source=source, limit=limit, offset=offset)
        return total, [
            SeasonMark(
                song=SongIdentity(library=libraries[library_id], normalized_path=path),
                season=row_season,
                status=row_status,
                source=row_source,
                reason=reason,
                score=score,
                title=title,
                artist=artist,
                album=album,
                path=file_path,
            )
            for library_id, path, row_season, row_status, row_source, reason, score, title, artist, album, file_path in rows
            if library_id in libraries
        ]

    def count_marks(self) -> list[SeasonCount]:
        """How many songs hold each status, per season and source."""
        return [
            SeasonCount(season, status, source, songs) for season, status, source, songs in self._repo.count_marks()
        ]

    def list_confirmed(self, seasons: Collection[str] | None = None) -> dict[SongIdentity, str]:
        """Every confirmed song (of *seasons* when given) with its season."""
        libraries = self._identities()
        return {
            SongIdentity(library=libraries[library_id], normalized_path=path): row_season
            for library_id, path, row_season in self._repo.list_confirmed(seasons)
            if library_id in libraries
        }

    def decision(self, song: SongIdentity) -> tuple[str, str, str, str | None] | None:
        """``(season, status, source, reason)`` when the user confirmed or rejected *song*'s season, else ``None``."""
        keys = self._keys([song])
        return self._repo.decision(keys[0]) if keys else None

    def set_marks(
        self,
        songs: Sequence[SongIdentity],
        *,
        season: str | None,
        status: str | None,
        source: str | None,
        reason: str | None = None,
    ) -> int:
        """Give *songs* one mark, replacing theirs; ``season=None`` clears it. Returns how many songs changed."""
        return self._repo.set_marks(self._keys(songs), season=season, status=status, source=source, reason=reason)

    def change_status(self, songs: Sequence[SongIdentity], *, status: str, from_statuses: Sequence[str]) -> int:
        """Move marked *songs* now in one of *from_statuses* to *status*; returns how many changed."""
        return self._repo.change_status(self._keys(songs), status=status, from_statuses=from_statuses)

    def carry_decision(self, keep: SongIdentity, copies: Sequence[SongIdentity]) -> bool:
        """Give *keep* the season decision of its *copies* when it has none (see the repository); True when it changed.

        Call it before the copies' records go: their marks go with them.
        """
        kept = self._keys([keep])
        if not kept:
            return False
        return self._repo.carry_decision(kept[0], self._keys(copies))

    def replace_suggestions(self, suggestions: Sequence[SeasonSuggestion]) -> int:
        """Make *suggestions* the only suggested songs (marked songs keep their mark); returns how many were stored."""
        ids = self._libraries.get_library_ids_by_uuids(list({s.song.library.library_uuid for s in suggestions}))
        rows = [
            (ids[s.song.library.library_uuid], s.song.normalized_path, s.season, s.source, s.reason, s.score)
            for s in suggestions
            if s.song.library.library_uuid in ids
        ]
        return self._repo.replace_suggestions(rows)
