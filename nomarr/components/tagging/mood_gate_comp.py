"""Which songs carry a mood, read from the same tags the tagger writes.

A mood mix only offers songs that carry the mood in their Nomarr mood tags.

The tagger writes a song's mood as the head's class label (as registered in the database, e.g. "Happy",
"Party-like") into ``nom:mood-strict`` / ``nom:mood-regular`` / ``nom:mood-loose``. The tiers are
inclusive (strict is also in regular, regular is also in loose; ``_make_inclusive_mood_tags``), so
``nom:mood-regular`` is the "regular tier or stronger" result: the standard "has this mood".
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.ml.segmentation.ml_mood_index_comp import _HEAD_OF
from nomarr.components.tagging.tag_query_comp import get_file_ids_with_exact_tag

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

MOOD_GATE_TAG = "nom:mood-regular"  # inclusive of nom:mood-strict
STRONGEST_MOOD_TAG = "nom:mood-strict"


def mood_label(db: Database, mood: str) -> str | None:
    """The label the tagger writes for *mood*: the registered output label of that head's mood class."""
    head, class_index = _HEAD_OF[mood]
    for model in db.ml.list_models():
        if model.model_stem != head:
            continue
        for output in db.ml.list_model_outputs(model.id):
            if output.output_index == class_index and output.label:
                return str(output.label)
    return None


def songs_with_mood(db: Database, mood: str, *, strongest: bool = False) -> set[SongIdentity] | None:
    """Every song that has *mood*; ``None`` if its label is unknown.

    That is ``nom:mood-regular`` or stronger, or only ``nom:mood-strict`` with *strongest*.
    """
    label = mood_label(db, mood)
    if label is None:
        return None
    return get_file_ids_with_exact_tag(db, STRONGEST_MOOD_TAG if strongest else MOOD_GATE_TAG, label)
