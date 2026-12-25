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


class TierCutoffValues(BaseModel):
    """The loose, regular and strict cut-off of one label, on the calibrated scale."""

    loose: float
    regular: float
    strict: float


class LabelCutoffsItem(BaseModel):
    """One output with shipped cut-offs: the ones it uses now and the ones Nomarr ships."""

    head: str
    output_index: int
    backbone: str
    label: str
    cutoffs: TierCutoffValues
    shipped: TierCutoffValues
    is_default: bool


class LabelCutoffsListResponse(BaseModel):
    outputs: list[LabelCutoffsItem]


class CutoffsUpdateResponse(BaseModel):
    """Whether the mood update started after the change."""

    reapply_started: bool
