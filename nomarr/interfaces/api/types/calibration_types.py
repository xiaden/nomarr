"""Pydantic response models for calibration endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class BackgroundStartResponse(BaseModel):
    """Response when starting a background task."""

    status: str
    message: str


class ApplyCalibrationResultResponse(BaseModel):
    """Structured result from an apply-calibration run."""

    processed: int
    failed: int
    total: int
    message: str


class MoodChange(BaseModel):
    """How many songs carried one mood in one tier before and after the last apply."""

    tier: str
    mood: str
    before: int
    after: int


class ApplyCalibrationStatusResponse(BaseModel):
    """Combined background apply lifecycle and progress snapshot."""

    status: Literal["idle", "running", "completed", "failed"]
    result: ApplyCalibrationResultResponse | None
    error: str | None
    total_files: int
    completed_files: int
    current_file: str | None
    is_running: bool
    mood_changes: list[MoodChange] = []


class ShippedCalibrationOutput(BaseModel):
    """One label's shipped calibration; ``spread`` counts songs in equal steps of the raw score from 0 to 1."""

    head: str
    label: str
    p5: float
    p95: float
    spread: list[int]


class ShippedCalibrationResponse(BaseModel):
    """The calibration this version ships and how many songs it was measured on."""

    release: int
    songs: int
    outputs: list[ShippedCalibrationOutput]


class HeadThresholdValues(BaseModel):
    """Tier cut-offs on the calibrated scale and segment-stability caps for one head."""

    loose: float
    regular: float
    strict: float
    max_std_strict: float
    max_std_regular: float
    max_std_any: float


class HeadThresholdsItem(BaseModel):
    """One classification head and the thresholds it uses."""

    head: str
    backbone: str
    labels: list[str]
    thresholds: HeadThresholdValues
    is_default: bool


class HeadThresholdsListResponse(BaseModel):
    heads: list[HeadThresholdsItem]
    defaults: HeadThresholdValues


class HeadThresholdsUpdateResponse(BaseModel):
    """Whether the mood update started after the change."""

    reapply_started: bool
