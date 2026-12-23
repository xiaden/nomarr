"""Text search API models (web UI)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from nomarr.helpers.constants.text_search import (
    TEXT_SEARCH_DEFAULT_LIMIT,
    TEXT_SEARCH_MAX_LIMIT,
    TEXT_SEARCH_MAX_QUERY_CHARS,
)

MoodFilter = Literal["happy", "sad", "aggressive", "relaxed", "party", "danceable"]


class TextSearchRequest(BaseModel):
    """A description of how the music should sound, and how many songs to return."""

    query: str = Field(..., min_length=1, max_length=TEXT_SEARCH_MAX_QUERY_CHARS)
    limit: int = Field(TEXT_SEARCH_DEFAULT_LIMIT, ge=1, le=TEXT_SEARCH_MAX_LIMIT)
    mood: MoodFilter | None = Field(None, description="Keep only songs that carry this mood")


class TextSearchSong(BaseModel):
    """One matching song."""

    file_id: str = Field(..., description="Opaque SongLocator token")
    title: str
    artist: str
    album: str
    score: float = Field(..., description="Cosine similarity of the song's sound to the description")


class TextSearchResponse(BaseModel):
    """The matching songs, best first."""

    songs: list[TextSearchSong]


class TextSearchBackfill(BaseModel):
    """Progress of the background work that makes the song vectors."""

    running: bool
    waiting_for_analysis: bool = Field(..., description="The run is waiting for the analysis of songs to finish")
    done: int
    total: int
    skipped: int = Field(..., description="Songs this run could not read")
    error: str | None = Field(..., description="Why the last run failed, if it did")
    gave_up: bool = Field(
        ..., description="Only in mode on: automatic runs stopped after repeated failures; Build starts them again"
    )
    waiting_retry: bool = Field(
        ..., description="Only in mode on: a run failed and an automatic retry is waiting for its time"
    )
    mode: Literal["not_started", "on", "stopped"] = Field(
        ...,
        description=(
            "not_started: nobody has pressed Build, so nothing starts by itself. "
            "on: Build was pressed; Nomarr makes missing vectors by itself, also after a restart. "
            "stopped: Stop was pressed; nothing starts by itself until the next Build, also after a restart"
        ),
    )


class TextSearchStatus(BaseModel):
    """Whether text search can answer, and what is left to prepare."""

    installed: bool = Field(..., description="The vibe model is part of this install")
    ready: bool = Field(..., description="At least one song can be found")
    missing: int = Field(..., description="Songs without a current vector that an automatic run will still try")
    unreadable: int = Field(
        ..., description="Songs without a vector whose file could not be read (not counted in missing)"
    )
    with_vector: int
    build: TextSearchBackfill


class TextSearchBackfillStarted(BaseModel):
    """Whether a run started (false: one is already running, or text search is not installed)."""

    started: bool
