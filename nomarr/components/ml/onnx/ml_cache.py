"""ONNXModelCache: grouped, warmable container for all discovered ONNX models.

The cache owns all backbone and head models for a given models directory.
Use :meth:`ONNXModelCache.create` to construct a fully-initialized
instance (the synchronous constructor stores parameters only).  It provides
two high-level controls:

- ``cache.warm = True`` — load all sessions.  Worker identity and database are
  retrieved from the process-local registry (see :mod:`nomarr.components.ml.resources.ml_worker_context_comp`);
  if no context is registered (tests), the coordinator check
  is skipped and models are loaded directly.  GPU models that don't fit are
  automatically retried on CPU.
- ``cache.warm = False`` — unload all sessions immediately.
- ``cache.device = "cpu"/"gpu"`` — transition all sessions to a new device;
  if the cache is warm, unloads and reloads them; otherwise just stores the
  device for the next warm cycle.

Workers own :class:`ONNXModelCache` instances, not the service layer.  Idle
eviction is implemented by the worker setting ``cache.warm = False``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.ml.onnx.ml_base import (
    BaseONNXModel,
    DevicePlacement,
    VramFitError,
)
from nomarr.components.ml.onnx.ml_discovery_comp import (
    discover_backbone_models,
    discover_head_models,
    discover_head_models_no_db,
)
from nomarr.components.ml.onnx.ml_pipeline import ONNXPipelineModel
from nomarr.components.ml.onnx.ml_pipeline_manifest import load_pipeline_manifest
from nomarr.components.ml.resources.ml_vram_oom_helper_comp import starting_vram_limit
from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel
from nomarr.components.ml.text_search.ml_vibe_text_comp import find_vibe_model

if TYPE_CHECKING:
    from collections.abc import Generator

    from nomarr.components.ml.onnx.ml_backbone import ONNXBackboneModel
    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


class ONNXModelCache:
    """Grouped, warmable container for all ONNX backbone and head models.

    Use :meth:`create` to construct a fully-initialized instance.  The
    synchronous constructor stores parameters only; model discovery
    (filesystem + database) happens in the factory.  No sessions are
    loaded until ``warm = True`` is set.

    Attributes:
        backbones: Backbone models keyed by backbone name (e.g. ``"effnet"``).
        heads: Head models keyed by backbone name; each value is a list of all
            head types for that backbone.

    """

    backbones: dict[str, ONNXBackboneModel]
    """Backbone models keyed by :attr:`ONNXBackboneModel.backbone_name`."""

    heads: dict[str, list[ONNXHeadModel]]
    """Head models keyed by backbone name; each list is sorted by model name."""

    def __init__(
        self,
        models_dir: str,
        device: DevicePlacement,
        db: Database | None = None,
    ) -> None:
        """Synchronous constructor. Does NOT perform I/O. Stores parameters only."""
        self._models_dir = models_dir
        self._device: DevicePlacement = device
        self.db = db
        self.backbones: dict[str, ONNXBackboneModel] = {}
        self.heads: dict[str, list[ONNXHeadModel]] = {}
        # Backbone -> its fused waveform-to-outputs graph (ml_pipeline). Such a backbone and
        # its heads are not loaded: the graph replaces them. GPU only; see _discover_pipelines.
        self.pipelines: dict[str, ONNXPipelineModel] = {}
        # Text search's audio graph, when the vibe model is installed. It is not a backbone: it has
        # no heads and makes no tags, only a vector per song.
        self.vibe: VibeAudioModel | None = None
        # Fused graphs given up because the GPU had no room for them, by backbone; see gpu_return_need_mb.
        self._spilled_pipelines: dict[str, ONNXPipelineModel] = {}

    def _discover(self) -> None:
        """Shared discovery logic. Discovers backbone models from filesystem and head models from database. Called by the create() factory."""
        backbone_list: list[ONNXBackboneModel] = discover_backbone_models(self._models_dir)
        head_list: list[ONNXHeadModel] = (
            discover_head_models(self._models_dir, self.db)
            if self.db is not None
            else discover_head_models_no_db(self._models_dir)
        )

        self.backbones = {m.backbone_name: m for m in backbone_list}

        self.heads = {}
        for head in head_list:
            self.heads.setdefault(head.meta.backbone, []).append(head)
        self._discover_pipelines()
        vibe_files = find_vibe_model(self._models_dir)
        self.vibe = VibeAudioModel(str(vibe_files.audio), vibe_files.tag) if vibe_files is not None else None

        logger.debug(
            "[cache] Discovered %d backbone(s), %d head(s) in %s (device=%s)",
            len(self.backbones),
            len(head_list),
            self._models_dir,
            self._device,
        )

    @classmethod
    def create(
        cls,
        models_dir: str,
        device: DevicePlacement,
        db: Database | None = None,
    ) -> ONNXModelCache:
        """Factory method. Performs model discovery (file I/O + DB queries). Use instead of direct construction."""
        instance = cls(models_dir, device, db)
        instance._discover()
        return instance

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _discover_pipelines(self) -> None:
        """Use a backbone's fused graph when it was built from exactly the installed models
        and outputs every head this cache runs. The graphs are built and measured for the
        GPU (FP16 musicnn, TF32 off), so the CPU keeps the separate models."""
        self.pipelines = {}
        if self._device != "gpu":
            return
        for backbone, heads in self.heads.items():
            if backbone not in self.backbones:
                continue
            manifest, why = load_pipeline_manifest(self._models_dir, backbone)
            if manifest is None:
                logger.info("[cache] %s runs as separate models: %s", backbone, why)
                continue
            missing = {h.meta.model_stem for h in heads} - set(manifest.heads)
            if missing:
                logger.info("[cache] %s runs as separate models: its graph lacks %s", backbone, sorted(missing))
                continue
            self.pipelines[backbone] = ONNXPipelineModel(manifest)
            logger.info("[cache] %s runs as one fused graph (%d heads)", backbone, len(manifest.heads))

    def _all_models(self) -> Generator[BaseONNXModel]:
        """Yield every model to load: a fused graph in place of the backbone and heads it covers."""
        for backbone, model in self.backbones.items():
            if backbone not in self.pipelines:
                yield model
        for backbone, head_list in self.heads.items():
            if backbone not in self.pipelines:
                yield from head_list
        yield from self.pipelines.values()

    def _load_vibe(self) -> None:
        """Load text search's audio graph on the cache's device, best effort, after the tagging models.

        Tagging never depends on it, so a GPU the coordinator has no room on leaves it unloaded
        (no CPU copy inside a GPU worker: every song would then run it on the CPU); any other
        failure is one warning. The background backfill makes the vectors of songs analysed
        without it. A rejection or failed load leaves no session and no VRAM promise behind
        (``load`` registers the promise only to create the session and releases it on failure).
        """
        vibe = self.vibe
        if vibe is None or vibe._session is not None:
            return
        try:
            vibe.load(self._device)
        except VramFitError:
            logger.info("[cache] VRAM coordinator rejected GPU for %s — vibe stays unloaded", vibe._path)
        except Exception:
            logger.warning("[cache] Vibe model %s failed to load; it stays unloaded", vibe._path, exc_info=True)

    def drop_pipeline(self, backbone: str) -> None:
        """Stop using *backbone*'s fused graph (it failed) and load its separate models instead."""
        pipeline = self.pipelines.pop(backbone, None)
        if pipeline is None:
            return
        pipeline.unload()
        if pipeline.spilled:
            self._spilled_pipelines[backbone] = pipeline
        for m in [self.backbones[backbone], *self.heads.get(backbone, [])]:
            if m._session is None:
                try:
                    m.device = self._device
                except VramFitError:
                    logger.info("[cache] VRAM coordinator rejected GPU for %s — loaded on CPU instead", m._path)
        logger.warning("[cache] %s fell back to separate models", backbone)

    def gpu_return_need_mb(self, db: Database) -> float | None:
        """GPU memory it would take, beside what this cache holds now, to load every model where it belongs.

        None when no model had to leave the GPU for lack of room. A fused graph that was given up comes back
        in place of its separate models, so what those hold on the GPU is taken off.
        """

        def limit(model: BaseONNXModel) -> int:
            return starting_vram_limit(db.app.get_model_vram_limit(model._path))

        need: list[int] = []
        replaced: list[BaseONNXModel] = []
        for backbone, pipeline in self._spilled_pipelines.items():
            separate = [self.backbones[backbone], *self.heads.get(backbone, [])]
            replaced += separate
            need.append(limit(pipeline) - sum(limit(m) for m in separate if m.device == "gpu"))
        others = [*self._all_models(), *([self.vibe] if self.vibe is not None else [])]
        need += [limit(m) for m in others if m.spilled and m not in replaced]
        return sum(need) / (1024 * 1024) if need else None

    # ------------------------------------------------------------------
    # warm
    # ------------------------------------------------------------------

    @property
    def warm(self) -> bool:
        """``True`` when every tagging model in the cache has a loaded ONNX session.

        Text search's audio graph (:attr:`vibe`) is not counted: tagging never waits for it.

        Setting to ``True`` loads all unloaded sessions.  Models that are
        rejected by the VRAM coordinator (GPU headroom exhausted) are
        automatically retried on CPU; a fused graph that cannot be loaded is
        replaced by its separate models.  Worker identity and database are
        retrieved from the process-local registry; no arguments required.

        After the tagging models, :attr:`vibe` is loaded on the cache's device only; a GPU the
        coordinator rejects, or a failed load, leaves it unloaded.

        Setting to ``False`` unloads all sessions immediately, vibe's included.

        A cache with no models is trivially warm (vacuous truth).
        """
        return all(m._session is not None for m in self._all_models())

    @warm.setter
    def warm(self, value: bool) -> None:
        if value:
            loaded = 0
            for backbone, pipeline in list(self.pipelines.items()):
                if pipeline._session is not None:
                    continue
                try:
                    pipeline.device = self._device
                    loaded += 1
                except Exception:
                    logger.warning("[cache] Fused graph of %s failed to load", backbone, exc_info=True)
                    self.drop_pipeline(backbone)
            for m in self._all_models():
                if m._session is not None:
                    continue
                try:
                    m.device = self._device
                except VramFitError:
                    logger.info(
                        "[cache] VRAM coordinator rejected GPU for %s — loaded on CPU instead",
                        m._path,
                    )
                loaded += 1
            self._load_vibe()
            logger.debug(
                "[cache] Warmed %d model(s) (preferred device=%s)",
                loaded,
                self._device,
            )
        else:
            for m in self._all_models():
                m.unload()
            if self.vibe is not None:
                self.vibe.unload()
            logger.info("[cache] Unloaded all %d models", self.model_count)

    @property
    def models_dir(self) -> str:
        """Root of the models tree (backbones, heads, and the GPU log-mel frontend)."""
        return self._models_dir

    # ------------------------------------------------------------------
    # device
    # ------------------------------------------------------------------

    @property
    def device(self) -> DevicePlacement:
        """Execution device for all sessions (``"cpu"`` or ``"gpu"``).

        Setting a new device:

        - If the cache is **warm**: transitions every model (unload + reload on
          new device) via :attr:`BaseONNXModel.device` setter.
        - If the cache is **cold**: stores the device; it will be used on the
          next ``warm = True`` call.
        """
        return self._device

    @device.setter
    def device(self, value: DevicePlacement) -> None:
        if value == self._device:
            return
        old = self._device
        self._device = value
        if self.warm:
            logger.info(
                "[cache] Transitioning %d models: %s -> %s",
                self.model_count,
                old,
                value,
            )
            for m in self._all_models():
                m.device = value
            if self.vibe is not None:
                self.vibe.unload()
                self._load_vibe()

    # ------------------------------------------------------------------
    # Informational
    # ------------------------------------------------------------------

    @property
    def model_count(self) -> int:
        """Total number of backbone + head models in this cache."""
        return len(self.backbones) + sum(len(h) for h in self.heads.values())
