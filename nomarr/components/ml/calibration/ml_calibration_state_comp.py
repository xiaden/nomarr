"""Which calibration the stored moods were made with, and the cut-offs of each label.

Absorbs the calibration-related ``db.*`` calls of the workflows so they never touch persistence directly.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated, transition_song_state
from nomarr.components.ml.calibration.ml_calibration_comp import (
    SHIPPED_CALIBRATION,
    SHIPPED_TIER_CUTOFFS,
    CalibrationKey,
    calibration_version,
)
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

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


def load_cutoff_overrides(db: Database) -> dict[CalibrationKey, TierCutoffs]:
    """The cut-offs people set in Research, by ``(head name, output index)``. Invalid stored ones are ignored."""
    result: dict[CalibrationKey, TierCutoffs] = {}
    for head_name, outputs in db.app.get_head_thresholds().items():
        for index, values in outputs.items():
            key = (head_name, int(index))
            if key not in SHIPPED_TIER_CUTOFFS:
                continue
            try:
                result[key] = TierCutoffs.from_dict(values)
            except TypeError, ValueError:
                logger.warning("[calibration] Ignoring invalid stored cut-offs for %s output %s", head_name, index)
    return result


def load_cutoffs(db: Database) -> dict[CalibrationKey, TierCutoffs]:
    """The cut-offs moods are decided with now: the shipped ones, each replaced where someone set their own."""
    return {**SHIPPED_TIER_CUTOFFS, **load_cutoff_overrides(db)}


def save_cutoff_override(db: Database, key: CalibrationKey, cutoffs: TierCutoffs | None) -> None:
    """Store the cut-offs of one label, or drop its override when ``cutoffs`` is None.

    Stored as ``{head name: {"<output index>": {loose, regular, strict}}}``.
    """
    head_name, index = key
    stored = db.app.get_head_thresholds()
    outputs = dict(stored.get(head_name, {}))
    if cutoffs is None:
        outputs.pop(str(index), None)
    else:
        outputs[str(index)] = cutoffs.to_dict()
    if outputs:
        stored[head_name] = outputs
    else:
        stored.pop(head_name, None)
    db.app.set_head_thresholds(stored)
