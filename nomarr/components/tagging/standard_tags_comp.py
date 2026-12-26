"""Which of a song's standard file tags (genre, artist, album, title) need rewriting.

Curate edits the ``default``-namespace tags Nomarr read from the file. On the
next tag write those edits go back into the file's own fields. Only a field
whose values, as Nomarr's reader would read the file now, differ from the
database is rewritten; every other field stays byte-for-byte as it was, so the
reader's lossy cases (a "Rock; Pop" string, an "Earth, Wind & Fire" artist
split on its comma) never rewrite files nobody edited.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.constants.file_tags import TAG_VALUE_MAX_LENGTH

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

STANDARD_TAG_NAMES = ("genre", "artist", "artists", "album", "title")
"""Default-namespace tags written back into the file's standard fields.

``year`` is left out: the reader takes it from the original year or date, else
the release's, so writing it back would replace a full date. ``label``
is never read from files, so there is nothing to compare it with.
"""

_MULTI_VALUED = frozenset({"genre", "artists"})


def standard_tag_changes(
    db_values: Mapping[str, Sequence[object]],
    file_values: Mapping[str, Sequence[object]],
) -> dict[str, list[str]]:
    """Fields to rewrite, each with its new values (an empty list removes the field).

    *db_values* are the song's ``default``-namespace tags; *file_values* are the
    same names as the reader reads the file now. Multi-valued fields compare in
    order, so a reorder reaches the file, but repeats never cause a rewrite; a
    rewritten multi-valued field takes the database's order. ``artist`` and
    ``artists`` are written together, because the reader derives each from the other.
    """
    changes: dict[str, list[str]] = {}
    for name in STANDARD_TAG_NAMES:
        want = list(dict.fromkeys(str(value) for value in db_values.get(name, ())))
        have = list(dict.fromkeys(str(value) for value in file_values.get(name, ())))
        if name in _MULTI_VALUED:
            if want != have:
                changes[name] = want
        elif want[:1] != have[:1]:
            changes[name] = want[:1]
    if "artist" in changes or "artists" in changes:
        for name in ("artist", "artists"):
            values = list(dict.fromkeys(str(value) for value in db_values.get(name, ())))
            if name not in changes and not any(len(value) >= TAG_VALUE_MAX_LENGTH for value in values):
                changes[name] = values[:1] if name == "artist" else values
    return changes
