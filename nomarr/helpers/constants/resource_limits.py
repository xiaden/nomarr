"""Fixed bounds of resource measurement and execution-tier choice."""

from __future__ import annotations

#: Intra-op threads of an ONNX Runtime session unless its model asks for another number. Head models are
#: tiny and the backbones run on the GPU, so more threads only add thread-stack memory.
ONNX_INTRA_OP_THREADS = 2

#: Smallest RAM budget (MB) that still allows tier 3 (CPU only): one backbone, its heads and
#: Python overhead.
MIN_RAM_FOR_CPU_ONLY_MB = 4096

#: Seconds an ``nvidia-smi`` call may take before the GPU is treated as unavailable
#: (a wedged driver otherwise blocks the caller).
NVIDIA_SMI_TIMEOUT_SECONDS = 5.0
