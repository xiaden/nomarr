"""Calibration apply operations for TaggingFacade.

The apply job itself runs in the pipeline service; this mixin exposes it and
the single-file tagging path.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import TYPE_CHECKING, Any, cast

from nomarr.helpers.dto.calibration_dto import WriteCalibratedTagsParams
from nomarr.workflows.calibration.explain_song_moods_wf import explain_song_moods_workflow
from nomarr.workflows.calibration.get_calibration_status_wf import get_calibration_status_workflow
from nomarr.workflows.calibration.write_calibrated_tags_wf import write_calibrated_tags_wf

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.pipeline_svc import LibraryPipelineService

    from .config import ApplyCalibrationCombinedStatusDict, TaggingFacadeConfig

logger = logging.getLogger(__name__)


class TaggingApplyMixin:
    """Calibration apply: single file now, or the whole library as a pipeline job."""

    db: Database
    cfg: TaggingFacadeConfig
    _config_service: ConfigService
    _pipeline: LibraryPipelineService

    def tag_file(self, file_path: str) -> None:
        """Write calibrated tags to a single audio file."""
        params = WriteCalibratedTagsParams(
            file_path=file_path,
            models_dir=self.cfg.models_dir,
            namespace=self.cfg.namespace,
            version_tag_key=self.cfg.version_tag_key,
            calibrate_heads=self._config_service.get("calibrate_heads", False),
        )
        write_calibrated_tags_wf(db=self.db, params=params)
        logger.info("Wrote calibrated tags: %s", file_path)

    def start_apply_calibration_background(self) -> bool:
        """Start applying calibration to every tagged song. Returns False if already running."""
        return self._pipeline.start_calibration_apply()

    def is_apply_running(self) -> bool:
        return self._pipeline.is_calibration_apply_running()

    def get_apply_combined_status(self) -> ApplyCalibrationCombinedStatusDict:
        """Lifecycle status and per-file progress of the calibration apply job."""
        return cast("ApplyCalibrationCombinedStatusDict", self._pipeline.get_calibration_apply_status())

    def explain_moods(self, song: SongIdentity) -> dict[str, Any]:
        """Why a song has its moods: raw and calibrated score and tier per head."""
        return explain_song_moods_workflow(self.db, self.cfg.models_dir, song)

    def get_calibration_status(self) -> dict[str, Any]:
        """Global calibration status with a per-library breakdown."""
        return asdict(get_calibration_status_workflow(db=self.db))
