"""Readiness of the cached section, mood and mood-subspace indexes."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.unit
@pytest.mark.proves("a response whose own readiness field says it is not ready")
def test_a_stale_format_cache_file_does_not_report_ready(tmp_path: Path) -> None:
    """Readiness is true only for a file the loader accepts: an old-format file reads as not ready."""
    import json

    import numpy as np

    from nomarr.components.ml.segmentation.ml_mood_index_comp import mood_index_file
    from nomarr.components.ml.segmentation.ml_mood_subspace_comp import mood_subspace_file
    from nomarr.components.ml.segmentation.ml_section_index_comp import index_file
    from nomarr.helpers.constants.section_thresholds import SECTION_THRESHOLDS
    from nomarr.services.section_index_svc import MOOD_BACKBONE, SectionIndexService

    def stale(path: Path) -> None:
        np.savez(path, meta=np.array(json.dumps({"format": 1, "dims": [], "moods": []})))

    service = SectionIndexService(db=MagicMock(), bts=MagicMock(), cache_dir=tmp_path)
    assert not service.mood_subspace_ready()
    assert not service.mood_status()["ready"]
    assert not any(row["ready"] for row in service.status()["backbones"])

    stale(mood_subspace_file(tmp_path))
    stale(mood_index_file(tmp_path, SECTION_THRESHOLDS[MOOD_BACKBONE]))
    for backbone, threshold in SECTION_THRESHOLDS.items():
        stale(index_file(tmp_path, backbone, threshold))

    assert not service.mood_subspace_ready()
    assert not service.mood_status()["ready"]
    assert not any(row["ready"] for row in service.status()["backbones"])
