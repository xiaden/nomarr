"""Publishing decided moods: the tags, the version they were made with, and what each song's file still owes."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.components.ml.calibration.ml_calibration_state_comp import mark_songs_calibrated
from nomarr.helpers.constants.file_states import STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_tag_dataclass import MoodReplacementCommand
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def publish_song_moods(db: Database, commands: Sequence[MoodReplacementCommand]) -> list[SongIdentity]:
    """Store the moods and scores of some songs in one transaction; return the songs that now have them.

    The rest stays not calibrated, so a later run decides it again. A song whose tags changed and whose
    file was up to date is queued for writing before it counts as calibrated: a retry would find its moods
    unchanged and never queue it.
    """
    if not commands:
        return []
    result = db.library.tags.replace_mood_tags_batch(commands)
    if result.missing_songs:
        logger.error(
            "[moods] %d song(s) are no longer in the library and got no moods: %s",
            len(result.missing_songs),
            ", ".join(sorted(song.normalized_path for song in result.missing_songs)[:20]),
        )
    if result.status not in ("UPDATED", "UNCHANGED"):
        logger.warning("[moods] The moods of %d song(s) were not stored (%s)", len(commands), result.status)
        return []
    if result.changed_songs:
        memberships = db.app.song_state_memberships(list(result.changed_songs))
        stale = [song for song in result.changed_songs if STATE_TAGS_CURRENT in memberships.get(song, set())]
        transition_song_state(db, stale, STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)
    missing = set(result.missing_songs)
    published = [command for command in commands if command.song not in missing]
    mark_songs_calibrated(db, [(command.song, command.calibration_version) for command in published])
    return [command.song for command in published]
