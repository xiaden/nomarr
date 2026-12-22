"""Genre sound check endpoints (Curate): do songs sound like the genre they carry?"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from nomarr.facades.genre_sound import GenreSoundFacade  # noqa: TC001 - FastAPI resolves Annotated at runtime
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dto.genre_sound_dto import (  # noqa: TC001 - used at runtime by pydantic models nearby
    GenreFixView,
    TellingVote,
)
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.helpers.tag_handle_codec import encode_tag_handle
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_genre_sound_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/genre-sound", tags=["Genre Sound Check"])


class VoteCountResponse(BaseModel):
    name: str
    votes: int


class TellingVoteResponse(BaseModel):
    """A genre among the voters, scored against how common it is, with its curation handle."""

    tag_id: str
    name: str
    votes: int
    voters: int
    base: float  # share of genre-tagged songs carrying it
    surprise: float  # -log10 chance that many random songs would carry it


class GenreRefResponse(BaseModel):
    """A genre value a song carries, with its curation handle."""

    tag_id: str
    name: str


class SoundIndexStatusResponse(BaseModel):
    ready: bool
    stale: bool
    songs: int | None
    built_at_ms: int | None
    building: bool
    done: int
    total: int
    error: str | None


class FamilySummaryResponse(BaseModel):
    family: str
    songs: int


class SmallGenreSongResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str
    genres: list[GenreRefResponse]
    voters: int
    telling: list[TellingVoteResponse]


class SmallGenreValueResponse(BaseModel):
    tag_id: str
    value: str
    family: str
    songs: int
    voters: int
    values: list[TellingVoteResponse]
    families: list[VoteCountResponse]
    members: list[SmallGenreSongResponse]


class SmallGenreValuesResponse(BaseModel):
    ready: bool
    total: int
    kept: int
    values: list[SmallGenreValueResponse]


class GenreFixResponse(BaseModel):
    """One suggested genre change for ``song_ids``, with the vote behind it and the genre's curation handle."""

    direction: Literal["add", "remove"]
    tag_id: str
    genre: str
    family: str
    song_ids: list[str]
    votes: int
    voters: int
    base: float
    strength: float


class SongGenreFixesResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    genres: list[GenreRefResponse]
    voters: int
    telling: list[TellingVoteResponse]
    fixes: list[GenreFixResponse]


class AlbumGenreFixesResponse(BaseModel):
    album: str
    album_artist: str
    songs_on_album: int
    strength: float
    shared: list[GenreFixResponse]
    songs: list[SongGenreFixesResponse]


class GenreFixesResponse(BaseModel):
    ready: bool
    total_albums: int
    dismissed: int
    albums: list[AlbumGenreFixesResponse]


class GenreExampleResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str
    votes: int
    voters: int


class GenreWikiResponse(BaseModel):
    title: str
    description: str
    extract: str
    url: str


class GenreAboutResponse(BaseModel):
    genre: str
    family: str
    songs: int
    wiki: GenreWikiResponse | None
    wiki_state: Literal["found", "none", "unavailable"]
    often_with: list[TellingVoteResponse]
    examples: list[GenreExampleResponse]


class DismissRequest(BaseModel):
    """Stop suggesting a fix for some songs (``dismissed``), or suggest it again."""

    direction: Literal["add", "remove"]
    genre: str
    song_ids: list[str]
    dismissed: bool = True


class KeepRequest(BaseModel):
    """Keep a small genre value as it is (``kept``), or list it again."""

    kind: Literal["value"]
    subject: str
    song_ids: list[str] = []
    kept: bool = True


class DismissResponse(BaseModel):
    changed_songs: int
    unchanged_songs: int


class KeepResponse(BaseModel):
    changed_tags: int
    unchanged_tags: int


def _genre_handle(value: str) -> str:
    return encode_tag_handle(TagRef(name="genre", value=value, namespace="default"))


def _telling(votes: list[TellingVote]) -> list[TellingVoteResponse]:
    return [TellingVoteResponse(tag_id=_genre_handle(v["name"]), **v) for v in votes]


def _fail(error: Exception, what: str) -> HTTPException:
    logger.error("[Web API] Error %s", what, exc_info=error)
    return HTTPException(status_code=500, detail=sanitize_exception_message(error, f"Failed to {what}"))


@router.get("/status", dependencies=[Depends(verify_session)], response_model=SoundIndexStatusResponse)
async def sound_index_status(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
) -> SoundIndexStatusResponse:
    """Whether the sound neighbour index is ready, out of date, or building."""
    return SoundIndexStatusResponse.model_validate(await asyncio.to_thread(service.status))


@router.post("/rebuild", dependencies=[Depends(verify_session)])
async def rebuild_sound_index(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
) -> dict[str, bool]:
    """Start rebuilding the sound neighbour index now."""
    return {"started": await asyncio.to_thread(service.rebuild)}


@router.get("/family", dependencies=[Depends(verify_session)], response_model=list[FamilySummaryResponse])
async def list_families(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
) -> list[FamilySummaryResponse]:
    """Genre families with their song counts, most songs first."""
    try:
        return [FamilySummaryResponse.model_validate(f) for f in await asyncio.to_thread(service.families)]
    except Exception as e:
        raise _fail(e, "list genre families") from e


@router.get("/small-values", dependencies=[Depends(verify_session)], response_model=SmallGenreValuesResponse)
async def small_genre_values(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    kept: Annotated[bool, Query(description="List only the values kept")] = False,
) -> SmallGenreValuesResponse:
    """Genre values with the fewest songs first, each with its songs and what their sound-alikes carry."""
    try:
        page = await asyncio.to_thread(service.small_values, limit=limit, offset=offset, kept=kept)
    except Exception as e:
        raise _fail(e, "list small genre values") from e
    if page is None:
        return SmallGenreValuesResponse(ready=False, total=0, kept=0, values=[])
    return SmallGenreValuesResponse(
        ready=True,
        total=page["total"],
        kept=page["kept"],
        values=[
            SmallGenreValueResponse(
                tag_id=_genre_handle(v["value"]),
                value=v["value"],
                family=v["family"],
                songs=v["songs"],
                voters=v["voters"],
                values=_telling(v["values"]),
                families=[VoteCountResponse.model_validate(c) for c in v["families"]],
                members=[
                    SmallGenreSongResponse(
                        file_id=m["file_id"],
                        title=m["title"],
                        artist=m["artist"],
                        album=m["album"],
                        genres=[GenreRefResponse(tag_id=_genre_handle(g), name=g) for g in m["genres"]],
                        voters=m["voters"],
                        telling=_telling(m["telling"]),
                    )
                    for m in v["members"]
                ],
            )
            for v in page["values"]
        ],
    )


def _fix(fix: GenreFixView) -> GenreFixResponse:
    return GenreFixResponse(tag_id=_genre_handle(fix["genre"]), **fix)


@router.get("/suggestions", dependencies=[Depends(verify_session)], response_model=GenreFixesResponse)
async def genre_suggestions(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    direction: Annotated[
        Literal["both", "add", "remove"], Query(description="Only adds, only removes, or both")
    ] = "both",
    family: Annotated[str | None, Query(description="Only fixes of genres in this family")] = None,
    dismissed: Annotated[bool, Query(description="List only the fixes dismissed")] = False,
) -> GenreFixesResponse:
    """Albums with genres to add or remove, strongest first. ``ready`` is false while the index builds."""
    try:
        page = await asyncio.to_thread(
            service.suggestions, limit=limit, offset=offset, direction=direction, family=family, dismissed=dismissed
        )
    except Exception as e:
        raise _fail(e, "list genre suggestions") from e
    if page is None:
        return GenreFixesResponse(ready=False, total_albums=0, dismissed=0, albums=[])
    return GenreFixesResponse(
        ready=True,
        total_albums=page["total_albums"],
        dismissed=page["dismissed"],
        albums=[
            AlbumGenreFixesResponse(
                album=album["album"],
                album_artist=album["album_artist"],
                songs_on_album=album["songs_on_album"],
                strength=album["strength"],
                shared=[_fix(f) for f in album["shared"]],
                songs=[
                    SongGenreFixesResponse(
                        file_id=song["file_id"],
                        title=song["title"],
                        artist=song["artist"],
                        genres=[GenreRefResponse(tag_id=_genre_handle(g), name=g) for g in song["genres"]],
                        voters=song["voters"],
                        telling=_telling(song["telling"]),
                        fixes=[_fix(f) for f in song["fixes"]],
                    )
                    for song in album["songs"]
                ],
            )
            for album in page["albums"]
        ],
    )


@router.get("/about", dependencies=[Depends(verify_session)], response_model=GenreAboutResponse)
async def genre_about(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
    genre: Annotated[str, Query(min_length=1, description="Genre value, e.g. Rockabilly")],
) -> GenreAboutResponse:
    """What a genre is: Wikipedia's account, its family, the genres it goes with, and its most typical songs."""
    try:
        about = await asyncio.to_thread(service.about, genre)
    except Exception as e:
        raise _fail(e, "describe genre") from e
    return GenreAboutResponse(
        genre=about["genre"],
        family=about["family"],
        songs=about["songs"],
        wiki=GenreWikiResponse.model_validate(about["wiki"]) if about["wiki"] else None,
        wiki_state=about["wiki_state"],  # type: ignore[arg-type]  # facade returns one of the three states
        often_with=_telling(about["often_with"]),
        examples=[GenreExampleResponse.model_validate(e) for e in about["examples"]],
    )


@router.post("/dismiss", dependencies=[Depends(verify_session)], response_model=DismissResponse)
async def dismiss_fix(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
    request: DismissRequest,
) -> DismissResponse:
    """Stop suggesting a genre fix for some songs, or suggest it again."""
    try:
        counts = await asyncio.to_thread(
            service.dismiss, request.direction, request.genre, request.song_ids, dismissed=request.dismissed
        )
    except Exception as e:
        raise _fail(e, "dismiss genre suggestion") from e
    return DismissResponse(**counts)


@router.post("/keep", dependencies=[Depends(verify_session)], response_model=KeepResponse)
async def keep_results(
    service: Annotated[GenreSoundFacade, Depends(get_genre_sound_service)],
    request: KeepRequest,
) -> KeepResponse:
    """Keep a small genre value out of the small-genres list, or list it again."""
    try:
        counts = await asyncio.to_thread(service.keep_value, request.subject, kept=request.kept)
    except Exception as e:
        raise _fail(e, "keep sound-check results") from e
    return KeepResponse(**counts)
