"""A backbone's whole analysis chain as one ONNX graph (scripts/tools/build_pipeline_models.py).

One call takes a decoded waveform and returns, per patch, the embeddings (stored as the embedding
stream), the loudness, and every head's scores, instead of ~16 model calls with the data crossing
between GPU and CPU. Loading, GPU memory placement and out-of-memory recovery are the same as for
every other model (:class:`BaseONNXModel`).

Songs run in blocks of ``_BACKBONE_BATCH_SIZE`` patches, the batch size Nomarr already uses
for every backbone call (tuned across its platform targets), so GPU memory stays bounded: each
block gets the slice of the waveform that holds exactly its patches, starting on a patch
boundary, so the patches, embeddings and loudness are those of the whole song.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from nomarr.components.ml.audio.ml_preprocess_comp import get_params
from nomarr.components.ml.onnx.ml_base import BaseONNXModel
from nomarr.components.ml.onnx.ml_pipeline_manifest import head_output_name
from nomarr.components.ml.onnx.ml_session_comp import _BACKBONE_BATCH_SIZE
from nomarr.helpers.constants.resource_limits import FUSED_MODEL_GPU_MB

if TYPE_CHECKING:
    from nomarr.components.ml.onnx.ml_pipeline_manifest import PipelineManifest


@dataclass(frozen=True)
class PipelineOutputs:
    """Everything one song's analysis needs from one backbone, per patch."""

    embeddings: np.ndarray  # [P, dim]
    loudness_db: np.ndarray  # [P]
    head_scores: dict[str, np.ndarray]  # head model stem -> [P, classes]


class ONNXPipelineModel(BaseONNXModel):
    """The fused waveform -> embeddings + loudness + head scores graph of one backbone."""

    #: Built and measured for the GPU (FP16, TF32 off): without room there, the separate models run instead.
    gpu_only = True

    def _session_options(self) -> dict[str, Any]:
        """The CUDA settings the graph was built and measured with (its manifest): TF32 off,
        so the in-graph DFT stays float32 exact; channels-last where the backbone is FP16."""
        return {"cuda_options": self.manifest.cuda_options} if self.manifest.cuda_options else {}

    def __init__(self, manifest: PipelineManifest) -> None:
        super().__init__(manifest.path)
        self.manifest = manifest
        self.params = get_params(manifest.backbone)
        self.block_patches = _BACKBONE_BATCH_SIZE

    def _start_limit_mb(self) -> int:
        return FUSED_MODEL_GPU_MB.get(self.manifest.backbone, super()._start_limit_mb())

    def _block_samples(self, patches: int) -> int:
        """Samples that hold exactly *patches* patches: the last frame of the last one needs n_fft samples."""
        params = self.params
        return ((patches - 1) * params.patch_hop + params.patch_frames - 1) * params.hop_length + params.n_fft

    def _full_block(self) -> np.ndarray:
        return np.zeros(self._block_samples(self.block_patches), dtype=np.float32)

    def _run(self, inputs: np.ndarray) -> np.ndarray:  # returns dict[str, np.ndarray]; see run_song
        if self._session is None:
            msg = "ONNXPipelineModel is not loaded — call load() first"
            raise RuntimeError(msg)
        names = ["embeddings", "loudness_db", *(head_output_name(s) for s in self.manifest.heads)]
        values = self._session.run(names, {"waveform": np.ascontiguousarray(inputs, dtype=np.float32)})
        return cast("np.ndarray", dict(zip(names, values, strict=True)))

    def patch_count(self, samples: int) -> int:
        """Patches ``extract_patches`` cuts from a waveform of *samples* samples."""
        params = self.params
        if samples < params.n_fft:
            return 0
        frames = (samples - params.n_fft) // params.hop_length + 1
        return 0 if frames < params.patch_frames else (frames - params.patch_frames) // params.patch_hop + 1

    def run_song(self, waveform: np.ndarray) -> PipelineOutputs | None:
        """The song's outputs, or ``None`` when it is too short for one patch."""
        params = self.params
        audio = np.ascontiguousarray(waveform, dtype=np.float32).reshape(-1)
        total = self.patch_count(audio.size)
        if total == 0:
            return None
        hop = params.patch_hop * params.hop_length  # samples between patch starts
        blocks: list[dict[str, np.ndarray]] = []
        for first in range(0, total, self.block_patches):
            count = min(self.block_patches, total - first)
            start = first * hop
            segment = audio[start : start + self._block_samples(count)]
            if self.manifest.pad_last_block and count < self.block_patches:
                # Silence to a full block: one input shape, so cuDNN's algorithm search runs once.
                rest = self._block_samples(self.block_patches) - segment.size
                segment = np.concatenate([segment, np.zeros(rest, dtype=np.float32)])
                outputs = {k: v[:count] for k, v in cast("dict[str, np.ndarray]", self.run(segment)).items()}
            else:
                outputs = cast("dict[str, np.ndarray]", self.run(segment))
            if outputs["embeddings"].shape[0] != count:
                msg = f"pipeline returned {outputs['embeddings'].shape[0]} patches for a block of {count}"
                raise RuntimeError(msg)
            blocks.append(outputs)

        def joined(name: str) -> np.ndarray:
            parts = [b[name] for b in blocks]
            return parts[0] if len(parts) == 1 else np.concatenate(parts)

        return PipelineOutputs(
            embeddings=joined("embeddings"),
            loudness_db=joined("loudness_db"),
            head_scores={stem: joined(head_output_name(stem)) for stem in self.manifest.heads},
        )
