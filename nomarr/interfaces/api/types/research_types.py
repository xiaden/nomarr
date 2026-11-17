"""API types for the blind playlist comparison (Research -> Compare)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SectionIndexBackbone(BaseModel):
    backbone: str
    threshold: float
    ready: bool
    songs: int | None = None
    sections: int | None = None
    built_at_ms: int | None = None


class SectionIndexBuild(BaseModel):
    running: bool
    backbone: str | None = None
    done: int
    total: int
    error: str | None = None


class SectionIndexStatus(BaseModel):
    backbones: list[SectionIndexBackbone]
    build: SectionIndexBuild


class CompareCounts(BaseModel):
    """Votes by method: playlist built from sections vs from the whole-song vector."""

    sections: int
    whole_song: int
    same: int
    skipped: int
    p_value: float | None = Field(description="Exact two-sided sign test over decided votes")


class CompareResult(BaseModel):
    overall: CompareCounts
    per_backbone: dict[str, CompareCounts]


class CompareExperiment(BaseModel):
    id: str
    target_votes: int
    length: int
    artist_cap: int
    started_at_ms: int
    revealed: bool
    votes: int = Field(description="Decided votes (A, B or same) so far")
    skipped: int
    finished: bool


class CompareHistoryItem(BaseModel):
    id: str
    target_votes: int
    length: int
    artist_cap: int
    started_at_ms: int
    ended_at_ms: int
    revealed_early: bool
    result: CompareResult


class CompareState(BaseModel):
    experiment: CompareExperiment
    open_trial_id: str | None = None
    result: CompareResult | None = Field(None, description="Only once the experiment is finished")
    history: list[CompareHistoryItem]
    index: SectionIndexStatus


class CompareSettings(BaseModel):
    target_votes: int = Field(30, ge=10, le=200)
    length: int = Field(100, ge=5, le=100)
    artist_cap: int = Field(2, ge=1, le=5)


class CompareSong(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str


class CompareTrial(BaseModel):
    id: str
    seed: CompareSong
    a: list[CompareSong]
    b: list[CompareSong]


class CompareVote(BaseModel):
    choice: str = Field(pattern="^(a|b|same|skip)$")


class IndexBuildStarted(BaseModel):
    started: bool
