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
    started_at_ms: int
    revealed: bool
    votes: int = Field(description="Decided votes (A, B or same) so far")
    skipped: int
    finished: bool


class CompareHistoryItem(BaseModel):
    id: str
    target_votes: int
    length: int
    artist_cap: int | None = Field(
        None, description="Songs-per-artist cap of experiments before 2026-11-29; none since"
    )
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


class DuelExperiment(BaseModel):
    id: str
    target_votes: int
    started_at_ms: int
    revealed: bool
    votes: int = Field(description="Duels answered (not skipped) so far")
    skipped: int
    finished: bool


class DuelCounts(BaseModel):
    sections: int
    whole_song: int
    both_fit: int = 0
    neither_fits: int = 0
    same: int = Field(0, description="The single tie answer of duels before 2026-11-29")
    skipped: int
    p_value: float | None = Field(None, description="Exact two-sided sign test over A/B answers")


class DuelQuestionResult(BaseModel):
    overall: DuelCounts
    per_backbone: dict[str, DuelCounts]
    per_mode: dict[str, DuelCounts] = Field(
        default_factory=dict, description="By kind of pick: top (best outside the other's top 100), outlier"
    )


class DuelResult(BaseModel):
    closer: DuelQuestionResult = Field(description="Which pick sounded closer to the seed")
    next: DuelQuestionResult = Field(description="Which pick the listener would rather hear next")


class DuelHistoryItem(BaseModel):
    id: str
    target_votes: int
    started_at_ms: int
    ended_at_ms: int
    revealed_early: bool
    result: DuelResult


class DuelState(BaseModel):
    experiment: DuelExperiment
    open_duel_id: str | None = None
    result: DuelResult | None = Field(None, description="Only once the experiment is finished")
    history: list[DuelHistoryItem]


class DuelSettings(BaseModel):
    target_votes: int = Field(75, ge=20, le=500)


class Duel(BaseModel):
    id: str
    seed: CompareSong
    a: CompareSong
    b: CompareSong


class DuelVote(BaseModel):
    closer: str | None = Field(None, pattern="^(a|b|both|neither)$")
    next: str | None = Field(None, pattern="^(a|b|both|neither)$")
    skip: bool = False


class MoodIndexStatus(BaseModel):
    ready: bool
    threshold: float | None = None
    songs: int | None = None
    built_at_ms: int | None = None
    build: SectionIndexBuild


class MoodCounts(BaseModel):
    sections: int
    whole_song: int
    both_fit: int
    neither_fits: int
    skipped: int
    p_value: float | None = Field(None, description="Exact two-sided sign test over A/B answers")


class MoodResult(BaseModel):
    overall: MoodCounts
    per_kind: dict[str, MoodCounts] = Field(description="unseeded, seeded")
    per_mood: dict[str, MoodCounts]
    per_mode: dict[str, MoodCounts] = Field(description="top, outlier")


class MoodHistoryItem(BaseModel):
    id: str
    target_votes: int
    started_at_ms: int
    ended_at_ms: int
    revealed_early: bool
    result: MoodResult


class MoodState(BaseModel):
    experiment: DuelExperiment
    open_duel_id: str | None = None
    result: MoodResult | None = Field(None, description="Only once the experiment is finished")
    history: list[MoodHistoryItem]
    index: MoodIndexStatus


class MoodDuel(BaseModel):
    id: str
    kind: str = Field(description="unseeded: which fits a {mood} playlist; seeded: built from the seed")
    mood: str
    seed: CompareSong | None = None
    a: CompareSong
    b: CompareSong


class MoodVote(BaseModel):
    answer: str | None = Field(None, pattern="^(a|b|both|neither)$")
    skip: bool = False
