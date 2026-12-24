"""SeasonalRepository: the season columns of the ``songs`` table (a song's season, its status and evidence).

A song holds at most one season mark. Suggestions fill only songs with no mark, so a confirmed or
rejected song is never overwritten by evidence; only a person's decision changes those.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, bindparam, func, select, update

from nomarr.helpers.constants.seasons import MARK_CONFIRMED, MARK_REJECTED, MARK_SUGGESTED, SOURCE_USER
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from sqlalchemy.orm import Session, scoped_session

_T = cast("Table", Song.__table__)
_TAGS = cast("Table", Tag.__table__)
_SONG_TAGS = cast("Table", SongTag.__table__)

#: ``(library_id, normalized_path, season, status, source, reason, score, title, artist, album, path)``
MarkRow = tuple[int, str, str, str, str, str, float | None, str, str, str, str]


class SeasonalRepository:
    """Reads and writes songs' season marks."""

    def __init__(self, session: Session | scoped_session[Session]) -> None:
        self._session = session

    def list_marks(
        self,
        *,
        season: str | None,
        status: str,
        source: str | None,
        limit: int,
        offset: int,
    ) -> tuple[int, list[MarkRow]]:
        """One page of songs with *status* (for *season* and *source* when given), and how many there are in all.

        Strongest evidence first (highest score), then by path. Title, artist and album are each song's
        smallest value of the tag.
        """
        conditions = [_T.c.season_status == status, _T.c.season.is_not(None)]
        if season is not None:
            conditions.append(_T.c.season == season)
        if source is not None:
            conditions.append(_T.c.season_source == source)

        def first_value(name: str) -> Any:
            return (
                select(func.min(_TAGS.c.value))
                .select_from(_SONG_TAGS.join(_TAGS, _TAGS.c.id == _SONG_TAGS.c.tag_id))
                .where(_SONG_TAGS.c.song_id == _T.c.id, _TAGS.c.namespace == "default", _TAGS.c.name == name)
                .scalar_subquery()
            )

        page = (
            select(
                _T.c.library_id,
                _T.c.normalized_path,
                _T.c.season,
                _T.c.season_status,
                _T.c.season_source,
                _T.c.season_reason,
                _T.c.season_score,
                first_value("title"),
                first_value("artist"),
                first_value("album"),
                _T.c.path,
            )
            .where(*conditions)
            .order_by(_T.c.season_score.desc().nulls_last(), _T.c.normalized_path, _T.c.library_id)
            .limit(limit)
            .offset(offset)
        )
        with map_persistence_exceptions(self._session):
            total = int(self._session.execute(select(func.count()).select_from(_T).where(*conditions)).scalar_one())
            rows = [
                (
                    int(r[0]),
                    str(r[1]),
                    str(r[2]),
                    str(r[3]),
                    str(r[4] or ""),
                    str(r[5] or ""),
                    float(r[6]) if r[6] is not None else None,
                    str(r[7] or ""),
                    str(r[8] or ""),
                    str(r[9] or ""),
                    str(r[10]),
                )
                for r in self._session.execute(page)
            ]
            return total, rows

    def count_marks(self) -> list[tuple[str, str, str, int]]:
        """``(season, status, source, songs)`` for every group of marked songs."""
        stmt = (
            select(_T.c.season, _T.c.season_status, _T.c.season_source, func.count())
            .where(_T.c.season.is_not(None), _T.c.season_status.is_not(None))
            .group_by(_T.c.season, _T.c.season_status, _T.c.season_source)
        )
        with map_persistence_exceptions(self._session):
            return [(str(r[0]), str(r[1]), str(r[2] or ""), int(r[3])) for r in self._session.execute(stmt)]

    def list_confirmed(self, seasons: Collection[str] | None = None) -> list[tuple[int, str, str]]:
        """``(library_id, normalized_path, season)`` of every confirmed song (of *seasons* when given)."""
        stmt = select(_T.c.library_id, _T.c.normalized_path, _T.c.season).where(
            _T.c.season_status == MARK_CONFIRMED, _T.c.season.is_not(None)
        )
        if seasons is not None:
            stmt = stmt.where(_T.c.season.in_(seasons))
        with map_persistence_exceptions(self._session):
            return [(int(r[0]), str(r[1]), str(r[2])) for r in self._session.execute(stmt)]

    def decision(self, song: tuple[int, str]) -> tuple[str, str, str, str | None] | None:
        """``(season, status, source, reason)`` of a confirmed or rejected song; ``None`` for any other."""
        stmt = select(_T.c.season, _T.c.season_status, _T.c.season_source, _T.c.season_reason).where(
            _T.c.library_id == song[0],
            _T.c.normalized_path == song[1],
            _T.c.season.is_not(None),
            _T.c.season_status.in_((MARK_CONFIRMED, MARK_REJECTED)),
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).first()
        return (row[0], row[1], row[2], row[3]) if row is not None else None

    def set_marks(
        self,
        songs: Sequence[tuple[int, str]],
        *,
        season: str | None,
        status: str | None,
        source: str | None,
        reason: str | None = None,
    ) -> int:
        """Give *songs* (``(library_id, normalized_path)``) one mark, replacing what they had; ``None`` season clears it.

        A person's decision: it overrides any earlier mark. Returns how many songs changed.
        """
        if not songs:
            return 0
        decided = now_ms().value if season is not None else None
        changed = 0
        by_library: dict[int, list[str]] = {}
        for library_id, path in songs:
            by_library.setdefault(library_id, []).append(path)
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                for library_id, paths in by_library.items():
                    result = self._session.execute(
                        update(_T)
                        .where(_T.c.library_id == library_id, _T.c.normalized_path.in_(paths))
                        .values(
                            season=season,
                            season_status=status if season is not None else None,
                            season_source=source if season is not None else None,
                            season_reason=reason if season is not None else None,
                            season_score=None,
                            season_decided_at=decided,
                        )
                    )
                    changed += int(result.rowcount)  # type: ignore[attr-defined]
            self._session.commit()
        return changed

    def change_status(self, songs: Sequence[tuple[int, str]], *, status: str, from_statuses: Sequence[str]) -> int:
        """Move marked *songs* now in one of *from_statuses* to *status*, keeping their season and evidence.

        Returns how many songs changed (songs with another status, or none, are left alone).
        """
        if not songs:
            return 0
        decided = now_ms().value
        changed = 0
        by_library: dict[int, list[str]] = {}
        for library_id, path in songs:
            by_library.setdefault(library_id, []).append(path)
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                for library_id, paths in by_library.items():
                    result = self._session.execute(
                        update(_T)
                        .where(
                            _T.c.library_id == library_id,
                            _T.c.normalized_path.in_(paths),
                            _T.c.season.is_not(None),
                            _T.c.season_status.in_(list(from_statuses)),
                        )
                        .values(season_status=status, season_decided_at=decided)
                    )
                    changed += int(result.rowcount)  # type: ignore[attr-defined]
            self._session.commit()
        return changed

    def carry_decision(self, keep: tuple[int, str], copies: Sequence[tuple[int, str]]) -> bool:
        """Give the song *keep* the season decision of one of *copies* when it has none of its own.

        A decision is a confirmed or a rejected mark; a suggestion is not one. The kept song's own decision
        always stays. Among the copies' decisions a mark the user set beats one from another source, then
        confirmed beats rejected, then the earlier copy in *copies* wins. The season, status, source, reason,
        score and decision time are copied as they were. Returns whether the kept song changed.
        """
        decided = (MARK_CONFIRMED, MARK_REJECTED)
        columns = (
            _T.c.season,
            _T.c.season_status,
            _T.c.season_source,
            _T.c.season_reason,
            _T.c.season_score,
            _T.c.season_decided_at,
        )
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                own = self._session.execute(
                    select(_T.c.season_status).where(
                        _T.c.library_id == keep[0], _T.c.normalized_path == keep[1], _T.c.season.is_not(None)
                    )
                ).first()
                if own is not None and own[0] in decided:
                    return False
                best: Any = None
                best_rank: tuple[bool, bool] | None = None
                for library_id, path in copies:
                    row = self._session.execute(
                        select(*columns).where(
                            _T.c.library_id == library_id,
                            _T.c.normalized_path == path,
                            _T.c.season.is_not(None),
                            _T.c.season_status.in_(decided),
                        )
                    ).first()
                    if row is None:
                        continue
                    rank = (row[2] == SOURCE_USER, row[1] == MARK_CONFIRMED)
                    if best_rank is None or rank > best_rank:
                        best, best_rank = row, rank
                if best is None:
                    return False
                result = self._session.execute(
                    update(_T)
                    .where(_T.c.library_id == keep[0], _T.c.normalized_path == keep[1])
                    .values(
                        season=best[0],
                        season_status=best[1],
                        season_source=best[2],
                        season_reason=best[3],
                        season_score=best[4],
                        season_decided_at=best[5],
                    )
                )
                changed = int(result.rowcount) > 0  # type: ignore[attr-defined]
            self._session.commit()
        return changed

    def replace_suggestions(self, rows: Sequence[tuple[int, str, str, str, str, float | None]]) -> int:
        """Make *rows* the only suggested songs; returns how many were stored.

        Each row is ``(library_id, normalized_path, season, source, reason, score)``. Earlier suggestions the
        scan made are dropped first; songs holding a confirmed or rejected mark keep it, and so does a mark a
        person made and then put back to review (its source is the person, not evidence a scan re-reads).
        """
        now = now_ms().value
        stored = 0
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(
                    update(_T)
                    .where(_T.c.season_status == MARK_SUGGESTED, _T.c.season_source != SOURCE_USER)
                    .values(
                        season=None,
                        season_status=None,
                        season_source=None,
                        season_reason=None,
                        season_score=None,
                        season_decided_at=None,
                    )
                )
                if rows:
                    stmt = (
                        update(_T)
                        .where(
                            _T.c.library_id == bindparam("b_library"),
                            _T.c.normalized_path == bindparam("b_path"),
                            _T.c.season_status.is_(None),
                        )
                        .values(
                            season=bindparam("b_season"),
                            season_status=MARK_SUGGESTED,
                            season_source=bindparam("b_source"),
                            season_reason=bindparam("b_reason"),
                            season_score=bindparam("b_score"),
                            season_decided_at=now,
                        )
                    )
                    params = [
                        {
                            "b_library": library_id,
                            "b_path": path,
                            "b_season": season,
                            "b_source": source,
                            "b_reason": reason[:255],
                            "b_score": score,
                        }
                        for library_id, path, season, source, reason, score in rows
                    ]
                    self._session.execute(stmt, params)
                    stored = int(
                        self._session.execute(
                            select(func.count()).select_from(_T).where(_T.c.season_status == MARK_SUGGESTED)
                        ).scalar_one()
                    )
            self._session.commit()
        return stored
