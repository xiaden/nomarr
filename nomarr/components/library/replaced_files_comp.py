"""Songs flagged for re-acquiring whose file got new audio.

A scan reads a changed file's tags, not its audio, so on its own it cannot tell a retagged file
from a replaced one: a replaced song would keep its flag, its old conversion record and the
analysis of the old audio. For the flagged songs, which are the ones expected to be replaced,
the scan therefore compares fingerprints and re-imports a song whose audio is another one, as the
tag writer does with a file replaced since the last scan. Other changed files are not
fingerprinted: it takes a full decode, which a retagged library could not afford.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_mutation_comp import set_chromaprint
from nomarr.components.library.move_detection_comp import fingerprint_new_files, song_identity_for
from nomarr.helpers.dataclasses.song_command_dataclass import SongReplacementInput, SongScanUpdate

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from nomarr.components.library.song_query_types import StateTaggedSong
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence import Database

logger = logging.getLogger(__name__)


def _is_flagged(db: Database, song: SongIdentity) -> bool:
    record = db.library.get_conversion(song)
    return record is not None and record[1] is not None


def reimport_replaced_songs(
    db: Database,
    library: Library,
    changed_entries: Sequence[dict[str, Any]],
    known_songs: Mapping[str, StateTaggedSong],
) -> int:
    """Re-import the flagged songs among *changed_entries* whose file holds other audio; returns how many.

    Call it before the changed entries are stored: once a song's new modified time is stored, no
    later scan looks at the file again. A song keeps its flag when its fingerprint is the same
    (only its tags changed) or when either fingerprint is missing. The user's season decision
    stays with the song.
    """
    flagged = [
        (entry, stored)
        for entry in changed_entries
        if (stored := known_songs[entry["path"]].candidate.song.chromaprint)
        and _is_flagged(db, song_identity_for(library, entry["normalized_path"]))
    ]
    fingerprints = fingerprint_new_files([entry for entry, _stored in flagged], library)
    replaced = 0
    for entry, stored in flagged:
        fingerprint = fingerprints[entry["path"]]
        if fingerprint is None or fingerprint == stored:
            continue
        song = song_identity_for(library, entry["normalized_path"])
        decision = db.seasonal.decision(song)
        db.library.replace_song_for_reimport(
            song,
            SongReplacementInput(
                path=entry["path"],
                scan=SongScanUpdate(
                    normalized_path=entry["normalized_path"],
                    file_size=entry["file_size"],
                    modified_time=entry["modified_time"],
                    duration_seconds=entry.get("duration_seconds"),
                ),
            ),
        )
        set_chromaprint(db, song, fingerprint)
        if decision is not None:
            season, status, source, reason = decision
            db.seasonal.set_marks([song], season=season, status=status, source=source, reason=reason)
        logger.info("Replaced file re-imported: %s", entry["path"])
        replaced += 1
    return replaced
