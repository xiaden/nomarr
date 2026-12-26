"""The conversion record on a song: what its file was before it was converted (or what analysis measured
of it), and why it is worth re-acquiring.

Two columns on the song row (``conversion_source``, ``reacquire_reason``), not tags. The source is
recorded once, the first time a file is assessed, and never overwritten: after a conversion it is the
only record of what the original was. The record follows the song when it is converted or moved.

The record also lives in the file, as its conversion note (``nom:conversionnote``, the source text
itself), but only for a song that was converted or dismissed: any other file can be measured again.
That is what lets a cleared library get its records back from the files.
"""

from __future__ import annotations

import dataclasses
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

import mutagen
from mutagen.mp4 import MP4Info
from mutagen.oggopus import OggOpusInfo
from mutagen.oggvorbis import OggVorbisInfo

from nomarr.components.conversion.format_policy_comp import (
    estimate_source,
    first_assessment_label,
    parse_source_label,
    reacquire_reason_of_label,
)
from nomarr.components.conversion.format_settings_comp import policy_from_database
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.helpers.constants.file_states import (
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.constants.format_conversion import NO_BETTER_COPY_SUFFIX

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from nomarr.components.conversion.format_policy_comp import FormatPolicy
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database


def conversion_source(db: Database, song: SongIdentity) -> str | None:
    """What the song's file was before conversion; ``None`` when never assessed."""
    record = db.library.get_conversion(song)
    return record[0] if record is not None else None


def record_conversion(db: Database, song: SongIdentity, *, source: str, reacquire: str | None) -> None:
    """Store a song's source description and re-acquire reason (none clears the flag)."""
    db.library.set_conversion(song, source=source, reacquire=reacquire)


def lidarr_delivered_to_folder(db: Database, song: SongIdentity) -> bool:
    """Whether an album download Lidarr was asked for reached the folder of *song* (see ``first_assessment_label``)."""
    return db.lidarr.folder_request_delivered(song.library.library_uuid, song.normalized_path)


def record_first_assessment(db: Database, song: SongIdentity, *, source: str) -> bool:
    """Store what analysis measured of a song's file, unless the song already has a source record.

    The re-acquire reason is the one the source has under the rules as stored; with rules that cannot be
    read there is none yet, and the next save of the rules works it out. A lossless source that still falls
    short after a Lidarr download is stored marked "no better copy".
    """
    try:
        policy = policy_from_database(db)
    except ValueError:
        return db.library.set_conversion_if_unset(song, source=source, reacquire=None)
    source = first_assessment_label(source, policy, sent=lidarr_delivered_to_folder(db, song))
    return db.library.set_conversion_if_unset(song, source=source, reacquire=reacquire_reason_of_label(source, policy))


def mark_no_better_copy(db: Database, song: SongIdentity) -> bool:
    """Mark a flagged song whose own Lidarr download arrived with the same sound as it had before.

    The file was replaced by a lossless copy that is no better, so its record gets the "no better copy" mark and
    the verdict under the rules as stored; the file is queued for the note. Returns whether the record changed.
    """
    source = conversion_source(db, song)
    parsed = parse_source_label(source) if source is not None else None
    if source is None or parsed is None or parsed.no_better or parsed.dismissed or not parsed.source.lossless:
        return False
    if not estimate_source(song.normalized_path, 0, None).lossless:  # a lossy file there is not the copy that came
        return False
    if not db.lidarr.song_request_arrived(song.library.library_uuid, song.normalized_path):
        return False
    try:
        policy = policy_from_database(db)
    except ValueError:
        return False
    marked = source + NO_BETTER_COPY_SUFFIX
    db.library.set_conversion(song, source=marked, reacquire=reacquire_reason_of_label(marked, policy))
    _queue_note_writes(db, [song])
    return True


# Extensions that hold more than one codec; the file's header says which.
_OPEN_EXTENSIONS = frozenset({".ogg", ".m4a", ".mp4"})


def _codec_in_header(path: Path) -> str | None:
    """The codec the file's stream header names (``opus``, ``vorbis``, ``aac``, ``alac``); ``None`` when it cannot tell."""
    try:
        info = getattr(mutagen.File(str(path)), "info", None)  # pyright: ignore[reportPrivateImportUsage]
    except Exception:  # an unreadable file keeps the estimate; the write itself reports a broken file
        return None
    if isinstance(info, OggOpusInfo):
        return "opus"
    if isinstance(info, OggVorbisInfo):
        return "vorbis"
    if isinstance(info, MP4Info):
        return "alac" if info.codec == "alac" else "aac"
    return None


def note_for_file(
    db: Database, song: SongIdentity, *, file_size: int, duration_seconds: float | None, path: Path | None = None
) -> tuple[str | None, bool]:
    """The conversion note a tag write puts in the song's file, and whether the database has a record of it.

    The note is the recorded source text, written only when the song was converted (the file's present codec,
    read as the dry run reads it, is not the codec recorded), dismissed or marked "no better copy". A song with
    none of these gets none, because its file can be measured again. Where the extension leaves the codec open
    (``.ogg``, ``.m4a``, ``.mp4``) and *path* is given, the codec is the one in the file's header.
    """
    record = db.library.get_conversion(song)
    source = record[0] if record is not None else None
    if source is None:
        return None, False
    parsed = parse_source_label(source)
    if parsed is None:
        return None, True
    present = estimate_source(song.normalized_path, file_size, duration_seconds)
    if path is not None and PurePosixPath(song.normalized_path).suffix.lower() in _OPEN_EXTENSIONS:
        codec = _codec_in_header(path)
        if codec is not None:
            present = dataclasses.replace(present, codec=codec)
    marked = parsed.dismissed or parsed.no_better
    return (source if marked or parsed.source.family != present.family else None), True


def dismiss(db: Database, song: SongIdentity) -> int:
    """Dismiss one flagged song: its record gets the dismissed mark, it leaves the list, and its file is queued for the note."""
    return _queue_note_writes(db, db.library.dismiss_reacquire(song))


def dismiss_album(db: Database, song: SongIdentity) -> int:
    """Dismiss every flagged song in the folder of *song*; returns how many."""
    return _queue_note_writes(db, db.library.dismiss_reacquire_album(song))


def _queue_note_writes(db: Database, songs: Sequence[SongIdentity]) -> int:
    if not songs:
        return 0
    transition_song_state(db, songs, STATE_WRITTEN, STATE_NOT_WRITTEN)
    memberships = db.app.song_state_memberships(list(songs))
    current = [song for song in songs if STATE_TAGS_CURRENT in memberships.get(song, set())]
    if current:
        transition_song_state(db, current, STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)
    return len(songs)


def refresh_reacquire(db: Database, policy: FormatPolicy) -> int:
    """Give every song the re-acquire reason its source record has under *policy*; returns the songs changed.

    Works per distinct source record, not per song, so a library of any size takes a handful of statements.
    """
    wanted: dict[str, str | None] = {}
    for source, current in db.library.list_conversion_groups():
        reason = reacquire_reason_of_label(source, policy)
        if reason != current:
            wanted[source] = reason
    return db.library.apply_reacquire_reasons(wanted) if wanted else 0


def count_left_out(db: Database, policy: FormatPolicy) -> int:
    """Songs marked "no better copy" (not dismissed) that the list would show if *policy* did not leave them out.

    Zero while the policy does not leave them out: then they are on the list.
    """
    if not policy.leave_out_no_better:
        return 0
    shown = dataclasses.replace(policy, leave_out_no_better=False)
    return sum(songs for label, songs in db.library.list_left_out_groups() if reacquire_reason_of_label(label, shown))
