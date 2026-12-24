"""Numbers of the format conversion policy."""

from __future__ import annotations

from typing import Final

VBR_LOWEST_SHARE: Final = 0.7
"""Lowest average bitrate, as a share of the bitrate asked for, that still counts as that bitrate.

A variable-bitrate encoder spends less on simple music: of 45,802 songs converted to Opus 160k
(2026-12-24), 12 % average under 160k, 0.3 % under 128k and 9 songs under 112k (0.7 of 160)."""
