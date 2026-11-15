"""Tagging service package."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .apply import TaggingApplyMixin
from .config import ApplyCalibrationCombinedStatusDict, TaggingFacadeConfig
from .curation import TaggingCurationMixin
from .query import TaggingQueryMixin
from .write import TaggingWriteMixin

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.pipeline_svc import LibraryPipelineService


class TaggingFacade(TaggingApplyMixin, TaggingWriteMixin, TaggingCurationMixin, TaggingQueryMixin):
    """Tagging domain API: file tags, curation, calibration apply and tag-write jobs."""

    def __init__(
        self,
        database: Database,
        cfg: TaggingFacadeConfig,
        pipeline: LibraryPipelineService,
        config_service: ConfigService,
    ) -> None:
        self.db = database
        self.cfg = cfg
        self._pipeline = pipeline
        self._config_service = config_service

    @property
    def namespace(self) -> str:
        """The tag namespace (e.g. ``nom``)."""
        return self.cfg.namespace


__all__ = [
    "ApplyCalibrationCombinedStatusDict",
    "TaggingFacade",
    "TaggingFacadeConfig",
]
