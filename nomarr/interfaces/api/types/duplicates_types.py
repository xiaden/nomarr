"""Duplicate songs API models (Curate -> Duplicates)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DuplicateMemberResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str
    path: str
    file_size: int
    duration_seconds: float | None
    recording_id: str | None
    suggested_keeper: bool
    sound_similarity: float | None = Field(None, description="Cosine similarity to the suggested keeper, if known")
    sound_doubt: bool
    duration_diff_s: float | None


class DuplicateGroupResponse(BaseModel):
    strength: Literal["recording", "fingerprint", "sound"]
    evidence: list[Literal["recording", "fingerprint", "sound"]]
    members: list[DuplicateMemberResponse]
    truncated: int


class DuplicatesResponse(BaseModel):
    groups: list[DuplicateGroupResponse]
    total_groups: int
    total_extra_copies: int = Field(..., description="Songs beyond one per group, across every group")
    by_strength: dict[str, int]
    reviewed_groups: int
    sound_index_ready: bool


class KeepBothRequest(BaseModel):
    song_ids: list[str] = Field(..., min_length=2, max_length=200)


class KeepBothResponse(BaseModel):
    pairs: int


class RemoveRequest(BaseModel):
    keep_song_id: str
    remove_song_ids: list[str] = Field(..., min_length=1, max_length=200)


class RemoveFailureResponse(BaseModel):
    path: str
    reason: str


class RemoveResponse(BaseModel):
    removed: int
    failed: list[RemoveFailureResponse]
