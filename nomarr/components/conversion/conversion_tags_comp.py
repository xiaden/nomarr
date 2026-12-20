"""The conversion record on a song: ``nom:source`` and ``nom:reacquire`` tags.

They are ordinary ``nom:`` tags in the database, so they follow the song when it
is converted or moved, are written into the file by the tag-write job, and show
up in Navidrome like any other Nomarr tag. ``nom:source`` is written once, the
first time a file is assessed, and never overwritten: after a conversion it is
the only record of what the original was.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.dataclasses.song_tag_dataclass import (
    REACQUIRE_TAG_NAME,
    SOURCE_TAG_NAME,
    SongTagAssignment,
    TagRef,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

_NAMESPACE = "nom"
_SOURCE = "nomarr-convert"


def conversion_value(assignments: Sequence[SongTagAssignment], name: str) -> str | None:
    """The song's value for one conversion tag (``SOURCE_TAG_NAME`` / ``REACQUIRE_TAG_NAME``)."""
    return next((str(a.value) for a in assignments if a.namespace == _NAMESPACE and a.name == name), None)


def record_conversion(db: Database, song: SongIdentity, *, source: str, reacquire: str | None) -> None:
    """Store a song's source description and re-acquire reason (none clears the flag)."""
    existing = db.library.list_tags_for_song(song)
    replaced = {SOURCE_TAG_NAME, REACQUIRE_TAG_NAME}
    assignments = [a for a in existing if not (a.namespace == _NAMESPACE and a.name in replaced)]
    assignments.append(SongTagAssignment(name=SOURCE_TAG_NAME, value=source, namespace=_NAMESPACE, source=_SOURCE))
    if reacquire:
        assignments.append(
            SongTagAssignment(name=REACQUIRE_TAG_NAME, value=reacquire, namespace=_NAMESPACE, source=_SOURCE)
        )
    db.library.replace_song_tags(song, assignments)


def clear_reacquire(db: Database, song: SongIdentity) -> bool:
    """Take the re-acquire flag off one song; ``False`` when it had none."""
    value = conversion_value(db.library.list_tags_for_song(song), REACQUIRE_TAG_NAME)
    if value is None:
        return False
    db.library.remove_song_tags(song, [TagRef(name=REACQUIRE_TAG_NAME, value=value, namespace=_NAMESPACE)])
    return True
