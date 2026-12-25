"""Which calibration the stored moods were made with, and each head's own thresholds.

Absorbs the calibration-related ``db.*`` calls of the workflows so they never touch persistence directly.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated, transition_song_state
from nomarr.components.ml.calibration.ml_calibration_comp import SHIPPED_CALIBRATION, calibration_version
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.head_thresholds_dataclass import HeadThresholds

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def current_calibration_version(db: Database) -> str:
    """The version moods decided now belong to (see ``calibration_version``)."""
    shipped = {head for head, _index in SHIPPED_CALIBRATION}
    labels = {
        (model.model_stem, output.output_index): output.label or ""
        for model in db.ml.list_models()
        if model.model_stem in shipped
        for output in db.ml.list_model_outputs(model.id)
        if output.output_index is not None
    }
    return calibration_version(labels)


def refresh_calibration_version(db: Database) -> int | None:
    """Store the current version; when it changed, send the calibrated songs back.

    Called at every start, after the models are registered and before any worker runs.

    Returns the songs that wait for new moods, or ``None`` when nothing changed or no version was stored
    (a new database, which has no moods yet).
    """
    stored = db.app.get_calibration_version()
    current = current_calibration_version(db)
    if stored == current:
        return None
    # The songs go back first: a stop in between leaves the old version stored, and the next start goes on.
    requeued = bulk_set_not_calibrated(db) if stored is not None else None
    db.app.set_calibration_version(current)
    return requeued


def mark_songs_calibrated(db: Database, updates: list[tuple[SongIdentity, str]]) -> None:
    """Record the calibration version each song's moods were made with, and mark the songs calibrated."""
    if updates and db.library.update_song_calibration_hashes(updates):
        transition_song_state(db, [song for song, _ in updates], STATE_NOT_CALIBRATED, STATE_CALIBRATED)


def load_head_thresholds(db: Database) -> dict[str, HeadThresholds]:
    """Per-head tier threshold overrides keyed by head name (heads absent use the defaults)."""
    stored = db.app.get_head_thresholds()
    result: dict[str, HeadThresholds] = {}
    for head_name, values in stored.items():
        try:
            result[head_name] = HeadThresholds.from_dict(values)
        except TypeError, ValueError:
            logger.warning("[calibration] Ignoring invalid stored thresholds for head %s", head_name)
    return result


def save_head_thresholds(db: Database, head_name: str, thresholds: HeadThresholds | None) -> None:
    """Store one head's thresholds, or drop its override when ``thresholds`` is None."""
    stored = db.app.get_head_thresholds()
    if thresholds is None:
        stored.pop(head_name, None)
    else:
        stored[head_name] = thresholds.to_dict()
    db.app.set_head_thresholds(stored)
