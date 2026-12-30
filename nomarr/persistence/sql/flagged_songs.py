"""Which flagged songs a re-acquire list, or an action on the whole of it, covers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import Table, case, or_, select

from nomarr.helpers.constants.format_conversion import EMPTY_FILE_REASON
from nomarr.helpers.like_pattern_helper import escape_like
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag

if TYPE_CHECKING:
    from sqlalchemy import ColumnElement

_SONGS = cast("Table", Song.__table__)
_TAGS = cast("Table", Tag.__table__)
_SONG_TAGS = cast("Table", SongTag.__table__)


def flag_reason(songs: Any = _SONGS) -> ColumnElement[Any]:
    """Why a row of *songs* (the table or an alias) is on the re-acquire list; NULL when it is not.

    An empty file is on it from the moment a scan stored its size, whatever was recorded about it before.
    """
    return case((songs.c.file_size == 0, EMPTY_FILE_REASON), else_=songs.c.reacquire_reason)


def flagged_songs(reason: str | None, search: str) -> list[ColumnElement[Any]]:
    """Conditions on ``songs`` for the flagged songs, narrowed to *reason* when given and to *search*.

    With *search* only songs that hold every word of it, each in the path, title, artist or album.
    """
    wanted: list[ColumnElement[Any]] = [flag_reason().is_not(None) if reason is None else flag_reason() == reason]
    for word in search.split():
        pattern = f"%{escape_like(word)}%"
        tagged = (
            select(_SONG_TAGS.c.song_id)
            .select_from(_SONG_TAGS.join(_TAGS, _TAGS.c.id == _SONG_TAGS.c.tag_id))
            .where(
                _TAGS.c.namespace == "default",
                _TAGS.c.name.in_(["title", "artist", "album"]),
                _TAGS.c.value.ilike(pattern, escape="\\"),
            )
        )
        wanted.append(or_(_SONGS.c.normalized_path.ilike(pattern, escape="\\"), _SONGS.c.id.in_(tagged)))
    return wanted
