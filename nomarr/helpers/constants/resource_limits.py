"""Fixed bounds of resource measurement and of the size of the worker pool."""

from __future__ import annotations

#: Intra-op threads of an ONNX Runtime session unless its model asks for another number. Head models are
#: tiny and the backbones run on the GPU, so more threads only add thread-stack memory.
ONNX_INTRA_OP_THREADS = 2

#: Share of the GPU's memory Nomarr fills at most; the rest is for the driver and fragmentation.
GPU_MEMORY_SHARE = 0.90

#: GPU memory (MB) a process holds for its CUDA context, on top of what its models reserve.
CUDA_CONTEXT_MB = 350

#: What one analysis worker is taken to need (MB): GPU memory until running workers have settled at their
#: real need, RAM until one is measured to hold more.
#: Production stores caps of 1,643 MB for the musicnn graph, 100 MB for effnet's and 513 MB for the
#: vibe model, about 2,600 MB with the CUDA context; two busy workers and the server together held
#: 3.7 to 4.7 GB of RAM.
WORKER_VRAM_MB = 3072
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
