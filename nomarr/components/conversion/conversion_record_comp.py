"""The conversion record on a song: what its file was before Nomarr converted it, and why it is
worth re-acquiring.

Two columns on the song row (``conversion_source``, ``reacquire_reason``), not tags: they are
Nomarr's own bookkeeping, never written into the file. The source is recorded once, the first time
a file is assessed, and never overwritten: after a conversion it is the only record of what the
original was. The record follows the song when it is converted or moved.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database


def conversion_source(db: Database, song: SongIdentity) -> str | None:
    """What the song's file was before conversion; ``None`` when never assessed."""
    record = db.library.get_conversion(song)
    return record[0] if record is not None else None


def record_conversion(db: Database, song: SongIdentity, *, source: str, reacquire: str | None) -> None:
    """Store a song's source description and re-acquire reason (none clears the flag)."""
    db.library.set_conversion(song, source=source, reacquire=reacquire)


def clear_reacquire(db: Database, song: SongIdentity) -> bool:
    """Take the re-acquire flag off one song; ``False`` when it had none."""
    return db.library.clear_reacquire(song)


def clear_album_reacquire(db: Database, song: SongIdentity) -> int:
    """Take the re-acquire flag off every flagged song in the folder of *song*; returns how many."""
    return db.library.clear_reacquire_album(song)
