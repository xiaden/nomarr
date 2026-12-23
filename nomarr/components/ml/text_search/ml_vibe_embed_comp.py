"""Makes the vibe vector of one song: the typed command the analysis and the backfill both store."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite

if TYPE_CHECKING:
    import numpy as np

    from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel

logger = logging.getLogger(__name__)


def embed_song_vibe(model: VibeAudioModel, waveform_32k: np.ndarray, path: str) -> BackboneVectorWrite | None:
    """The song's vibe vector as a storage command, or ``None`` when it has no audio or the model failed.

    The model version goes in ``model_suite_hash``, so a vector made by an older model is found later
    and made again. A failure is logged and returns ``None``: the vibe vector is never worth failing
    a song's analysis for.
    """
    try:
        result = model.embed_song(waveform_32k)
    except Exception:
        logger.warning("[vibe] Could not embed %s", path, exc_info=True)
        return None
    if result is None:
        return None
    vector, windows = result
    return BackboneVectorWrite(vector=tuple(float(x) for x in vector), model_suite_hash=model.tag, num_segments=windows)
