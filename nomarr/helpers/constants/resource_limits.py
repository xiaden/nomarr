"""Fixed bounds of resource measurement and of the size of the worker pool."""

from __future__ import annotations

#: Intra-op threads of an ONNX Runtime session unless its model asks for another number. Head models are
#: tiny and the backbones run on the GPU, so more threads only add thread-stack memory.
ONNX_INTRA_OP_THREADS = 2

#: Share of the GPU's memory Nomarr fills at most; the rest is for the driver and fragmentation.
GPU_MEMORY_SHARE = 0.90

#: GPU memory (MB) a process holds for its CUDA context, on top of what its models reserve.
CUDA_CONTEXT_MB = 350

#: GPU memory limit (MB) each kind of model starts with, by backbone where that matters. Songs reach the
#: models in blocks of bounded size, so a model's need is that of its largest block, whatever the song.
#: Measured 2026-12-24 on an RTX 2080 Ti as the smallest limit a full block runs in: fused musicnn 456,
#: fused effnet 100, vibe 480; separately musicnn 840 and effnet 80. A model that needs more on another
#: GPU raises its own limit when it loads.
FUSED_MODEL_GPU_MB = {"musicnn": 480, "effnet": 112}
BACKBONE_GPU_MB = {"musicnn": 864, "effnet": 96}
VIBE_GPU_MB = 512
HEAD_GPU_MB = 32
OTHER_MODEL_GPU_MB = 64

#: The least one analysis worker is taken to need (MB); more once a running one settles at or holds more.
#: GPU: the fused graphs, the vibe model and the CUDA context. RAM: two busy workers and the server
#: together held 3.7 to 4.7 GB.
WORKER_VRAM_MB = 1536
WORKER_RAM_MB = 2048

#: RAM (MB) left free when a worker is added: long songs need more than the usual song for a moment.
RAM_RESERVE_MB = 1024

#: Free RAM (MB) without which no worker is started and no worker loads its models.
MIN_RAM_TO_LOAD_MODELS_MB = 1024

#: CPU cores each worker is counted with, so that decoding (and, without a GPU, the models) keeps up.
CORES_PER_GPU_WORKER = 2
CORES_PER_CPU_WORKER = 4

#: A GPU at least this busy (percent) gains nothing from another worker.
GPU_BUSY_PERCENT = 95

#: CPU time (percent, without low-priority work) from which decoding could not feed another worker.
CPU_BUSY_PERCENT = 90

#: Seconds an ``nvidia-smi`` call may take before the GPU is treated as unavailable
#: (a wedged driver otherwise blocks the caller).
NVIDIA_SMI_TIMEOUT_SECONDS = 5.0
