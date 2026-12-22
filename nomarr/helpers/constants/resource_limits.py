"""Fixed bounds of resource measurement and execution-tier choice."""

from __future__ import annotations

#: Smallest RAM budget (MB) that still allows tier 3 (CPU only): one backbone, its heads and
#: Python overhead.
MIN_RAM_FOR_CPU_ONLY_MB = 4096

#: Seconds an ``nvidia-smi`` call may take before the GPU is treated as unavailable
#: (a wedged driver otherwise blocks the caller).
NVIDIA_SMI_TIMEOUT_SECONDS = 5.0
