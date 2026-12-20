"""Find written songs that carry none of the tags Nomarr writes for its heads."""

from __future__ import annotations

import logging
from collections import Counter
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_state_comp import (
    count_songs_in_state,
    get_songs_with_incomplete_tags,
    transition_song_state,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.helpers.constants.file_states import STATE_NOT_WRITTEN, STATE_WRITTEN
from nomarr.helpers.constants.head_shares import HEAD_SHARE_CLASSES, SHARE_TAG_PREFIX

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def validate_library_tags_workflow(
    db: Database,
    models_dir: str,
    library: Library | None = None,
    namespace: str = "nom",
    auto_repair: bool = True,
) -> dict[str, Any]:
    """Find written songs whose stored tags hold none of the heads' shares.

    Nomarr writes one ``nom:share-<slug>`` per head (``HEAD_SHARE_CLASSES``). A
    song may lack some (an instrumental has no vocal-pitch share), so a song is
    *incomplete* only when it carries none of them. Auto-repair removes the
    ``written`` edge so the file is rediscovered for tag writing.

    Args:
        db: Database instance
        models_dir: Path to ML models
        library: Optional domain ``Library`` to restrict validation scope; when
            None, every written file across all libraries is validated.
        namespace: Tag namespace (default ``"nom"``)
        auto_repair: If True, transition incomplete files back to not_written
            so the tag worker reprocesses them.

    Returns:
        Validation summary dict with ``files_checked``, ``complete_files``,
        ``incomplete_files``, ``files_repaired``, ``missing_names_summary``,
        ``expected_heads``, and ``details``. ``details`` is the list of typed
        ``IncompleteTagCandidate`` values for the incomplete files. When no model
        heads are discovered, the early return reports zeroed counts and omits
        ``details`` (no candidates are computed).

    """
    heads = discover_heads(models_dir, db)
    expected_heads: list[dict[str, Any]] = [
        {
            "head_key": f"{head.backbone}:{head.name}",
            "tag_name": f"{SHARE_TAG_PREFIX}{HEAD_SHARE_CLASSES[head.name][1]}",
        }
        for head in heads
        if head.name in HEAD_SHARE_CLASSES
    ]

    expected_count = len(expected_heads)
    if expected_count == 0:
        return {
            "files_checked": 0,
            "complete_files": 0,
            "incomplete_files": 0,
            "files_repaired": 0,
            "missing_names_summary": {},
            "expected_heads": 0,
        }

    namespace_prefix = f"{namespace}:"

    results = get_songs_with_incomplete_tags(
        db,
        expected_heads=expected_heads,
        namespace_prefix=namespace_prefix,
        library=library,
    )

    # ``get_songs_with_incomplete_tags`` returns typed ``IncompleteTagCandidate``
    # values. Each candidate carries its semantic ``SongIdentity`` locator and its
    # missing head names directly, so no raw row, integer identity, or resolver is
    # consulted here (ADR-048; locator-addressing contract).
    incomplete = [candidate for candidate in results if candidate.missing_count > 0]
    missing_counter: Counter[str] = Counter()
    for candidate in incomplete:
        for head_key in candidate.missing_heads:
            missing_counter[head_key] += 1

    repaired = 0
    if auto_repair and incomplete:
        identities = [candidate.identity for candidate in incomplete]
        transition_song_state(db, identities, STATE_WRITTEN, STATE_NOT_WRITTEN)
        repaired = len(incomplete)

    checked = count_songs_in_state(db, STATE_WRITTEN, library)
    return {
        "files_checked": checked,
        "complete_files": checked - len(incomplete),
        "incomplete_files": len(incomplete),
        "files_repaired": repaired,
        "missing_names_summary": dict(missing_counter),
        "expected_heads": expected_count,
        "details": incomplete,
    }
