"""The file names of Nomarr's tags, decided from the registered heads.

A head's score is written to files as ``nom:{label}``; the backbone is appended
(``nom:{label}_{backbone}``) only for a label that two registered heads share. The
mapping itself lives in ``helpers/tag_key_mapping``; this module supplies the
registered heads' labels to it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.tagging.mood_labels_comp import MOOD_MAPPING, normalize_tag_label
from nomarr.helpers.tag_key_mapping import FileTagNames, file_label, shared_labels

if TYPE_CHECKING:
    from nomarr.persistence.db import Database


def load_file_tag_names(db: Database) -> FileTagNames:
    """Build the database-name to file-name mapping from the fully configured registered heads.

    A regression head tags its mood terms (``MOOD_MAPPING``), every other head the
    labels of its labelled outputs, normalized as the key is (``non_*`` to ``not_*``) and then written as a file label.
    """
    labels_by_head: list[set[str]] = []
    for model in db.ml.list_models():
        if not model.fully_configured:
            continue
        mood_terms = MOOD_MAPPING.get(model.model_stem)
        if mood_terms is not None:
            labels_by_head.append({file_label(term) for term in mood_terms})
            continue
        outputs = db.ml.list_model_outputs(model.id)
        labels_by_head.append(
            {file_label(normalize_tag_label(o.label)) for o in outputs if o.fully_labeled and o.label}
        )
    return FileTagNames(shared_labels(labels_by_head))
