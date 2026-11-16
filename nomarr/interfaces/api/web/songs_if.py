"""Library file and tag endpoints for the web UI."""

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dto.library_dto import SearchFilesQuery
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import sign_play_link, verify_play_link, verify_session
from nomarr.interfaces.api.id_codec import decode_library_name, encode_song_locator
from nomarr.interfaces.api.types.library_types import (
    ErroredFileItemResponse,
    ErroredFilesResponse,
    FileTagsResponse,
    RetryErroredRequest,
    RetryErroredResponse,
    SearchFilesResponse,
    TagCleanupResponse,
    UniqueTagKeysResponse,
)
from nomarr.interfaces.api.web.dependencies import get_library_service, get_tagging_service, resolve_song_locator

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.facades.library import LibraryFacade
    from nomarr.facades.tagging import TaggingFacade

router = APIRouter(prefix="/library", tags=["Library"])


async def _resolve_library(library_service, raw_name: str) -> Library:
    """Resolve a URL-encoded natural library name to a domain ``Library`` (mechanism A)."""
    name = decode_library_name(raw_name)
    library = await asyncio.to_thread(library_service.get_library_by_name, name)
    if library is None:
        raise HTTPException(status_code=404, detail="Library not found")
    return cast("Library", library)


class FileIdsRequest(BaseModel):
    """Request body for fetching files by semantic SongLocator tokens."""

    file_ids: list[str] = Field(
        ...,
        description="List of opaque nom1 SongLocator tokens to fetch",
        max_length=500,
    )


class TagSearchRequest(BaseModel):
    """Request body for searching files by tag value."""

    tag_key: str = Field(..., description="Tag key to search (e.g., 'nom:bpm', 'genre')")
    target_value: float | str = Field(..., description="Target value (float for distance sort, string for exact match)")
    limit: int = Field(100, ge=1, le=500, description="Maximum results")
    offset: int = Field(0, ge=0, description="Pagination offset")


@router.get("/file/search", dependencies=[Depends(verify_session)])
async def search_songs(
    q: Annotated[str, Query(description="Search query for artist/album/title")] = "",
    artist: Annotated[str | None, Query(description="Filter by artist name")] = None,
    album: Annotated[str | None, Query(description="Filter by album name")] = None,
    tag_key: Annotated[str | None, Query(description="Filter by files with this tag key")] = None,
    tag_value: Annotated[str | None, Query(description="Filter by files with tag key=value")] = None,
    tagged_only: Annotated[bool, Query(description="Only show tagged files")] = False,
    limit: Annotated[int, Query(ge=1, le=1000, description="Max results")] = 100,
    offset: Annotated[int, Query(ge=0, description="Pagination offset")] = 0,
    library_service: "LibraryFacade" = Depends(get_library_service),
) -> SearchFilesResponse:
    """Search library files with optional filtering.

    Returns paginated list of files with metadata.
    """
    try:
        query = SearchFilesQuery(
            query_text=q,
            artist=artist,
            album=album,
            tag_key=tag_key,
            tag_value=tag_value,
            tagged_only=tagged_only,
            limit=limit,
            offset=offset,
        )
        result = await asyncio.to_thread(library_service.search_files, query)
        return SearchFilesResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error searching library files")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to search files")) from e


@router.post("/file/by-ids", dependencies=[Depends(verify_session)])
async def get_files_by_ids(
    request: FileIdsRequest,
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
) -> SearchFilesResponse:
    """Get files by their semantic SongLocator tokens with full metadata and tags.

    Used for batch lookup (e.g., when browsing songs for an entity).
    Returns files in the same order as the input SongLocator tokens where possible.

    Each inbound id is an opaque ``nom1`` SongLocator token; malformed tokens are
    rejected with 400 and unknown library/song locators with 404.
    """
    try:
        locators = await asyncio.gather(*(resolve_song_locator(library_service, fid) for fid in request.file_ids))
        result = await asyncio.to_thread(library_service.get_files_by_ids, list(locators))
        return SearchFilesResponse.from_dto(result)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error getting files by SongLocator tokens")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get files")) from e


@router.post("/file/by-tag", dependencies=[Depends(verify_session)])
async def search_songs_by_tag(
    request: TagSearchRequest,
    tagging_service: Annotated["TaggingFacade", Depends(get_tagging_service)],
) -> SearchFilesResponse:
    """Search files by tag value with distance sorting (float) or exact match (string).

    For float values: Returns files sorted by absolute distance from target value.
    For string values: Returns files with exact match on the tag value.
    """
    try:
        result = await asyncio.to_thread(
            tagging_service.search_songs_by_tag,
            tag_key=request.tag_key,
            target_value=request.target_value,
            limit=request.limit,
            offset=request.offset,
        )
        return SearchFilesResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error searching files by tag")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to search files")) from e


@router.get("/file/tag/unique-keys", dependencies=[Depends(verify_session)])
async def get_unique_tag_keys(
    nomarr_only: Annotated[bool, Query(description="Only show Nomarr tags")] = False,
    tagging_service: "TaggingFacade" = Depends(get_tagging_service),
) -> UniqueTagKeysResponse:
    """Get list of unique tag keys for filtering.

    Returns all distinct tag keys found in the database.
    """
    try:
        result = await asyncio.to_thread(tagging_service.get_unique_tag_keys, nomarr_only=nomarr_only)
        return UniqueTagKeysResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting unique tag keys")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get tag keys")) from e


@router.get("/file/tag/values", dependencies=[Depends(verify_session)])
async def get_unique_tag_values(
    tag_key: Annotated[str, Query(description="Tag key to get values for")],
    nomarr_only: Annotated[bool, Query(description="Only show Nomarr tag values")] = True,
    tagging_service: "TaggingFacade" = Depends(get_tagging_service),
) -> UniqueTagKeysResponse:
    """Get list of unique values for a specific tag key.

    Returns all distinct values for the given tag key.
    """
    try:
        result = await asyncio.to_thread(
            tagging_service.get_unique_tag_values, tag_key=tag_key, nomarr_only=nomarr_only
        )
        return UniqueTagKeysResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting unique tag values")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get tag values")) from e


@router.get("/file/tag/mood-values", dependencies=[Depends(verify_session)])
async def get_unique_mood_values(
    mood_tier: Annotated[str, Query(description="Mood tier (mood-strict, mood-regular, mood-loose)")] = "mood-strict",
    limit: Annotated[int, Query(description="Maximum values to return")] = 100,
    tagging_service: "TaggingFacade" = Depends(get_tagging_service),
) -> UniqueTagKeysResponse:
    """Get unique individual mood values from tuple string tags.

    Parses mood tags stored as tuple strings like "('aggressive', 'party-like')"
    and extracts individual mood terms.

    Returns:
        List of unique mood values (e.g., ["aggressive", "happy", "party-like"])

    """
    try:
        result = await asyncio.to_thread(tagging_service.get_unique_mood_values, mood_tier=mood_tier, limit=limit)
        return UniqueTagKeysResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting unique mood values")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get mood values")) from e


@router.post("/cleanup-tag", dependencies=[Depends(verify_session)])
async def cleanup_orphaned_tags(
    dry_run: Annotated[bool, Query(description="Preview orphaned tags without deleting")] = False,
    tagging_service: "TaggingFacade" = Depends(get_tagging_service),
) -> TagCleanupResponse:
    """Clean up orphaned tags (tags not referenced by any file).

    This endpoint identifies and removes tags from the tags table that are
    no longer referenced by any file via the song_tags junction table. Useful for database maintenance
    after deleting files or changing tag structures.
    """
    try:
        result = await asyncio.to_thread(tagging_service.cleanup_orphaned_tags, dry_run=dry_run)
        return TagCleanupResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error cleaning up orphaned tags")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to clean up tags")) from e


class MoodHeadExplanation(BaseModel):
    """One head's contribution to a song's moods."""

    head: str
    backbone: str
    label: str
    raw: float | None
    calibrated: float
    tier: str | None


class MoodExplanationResponse(BaseModel):
    """Why a song has its moods."""

    available: bool
    calibrated: bool
    heads: list[MoodHeadExplanation]
    moods: dict[str, list[str]]


@router.get("/file/{file_id}/mood-explanation", dependencies=[Depends(verify_session)])
async def explain_file_moods(
    file_id: str,
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    tagging_service: Annotated["TaggingFacade", Depends(get_tagging_service)],
) -> MoodExplanationResponse:
    """Each head's raw score, calibrated score and tier, and the moods they produce."""
    song = await resolve_song_locator(library_service, file_id)
    return MoodExplanationResponse(**await asyncio.to_thread(tagging_service.explain_moods, song))


@router.get("/file/{file_id}/tag", dependencies=[Depends(verify_session)])
async def get_file_tags(
    file_id: str,
    nomarr_only: Annotated[bool, Query(description="Only return Nomarr-generated tags")] = False,
    library_service: "LibraryFacade" = Depends(get_library_service),
) -> FileTagsResponse:
    """Get all tags for a specific file."""
    locator = await resolve_song_locator(library_service, file_id)
    try:
        result = await asyncio.to_thread(lambda: library_service.get_song_tags(song=locator, nomarr_only=nomarr_only))
        return FileTagsResponse.from_dto(result)
    except ValueError:
        raise HTTPException(status_code=404, detail="File not found") from None
    except Exception as e:
        logger.exception(f"[Web API] Error getting tags for file {encode_song_locator(locator)}")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get file tags")) from e


@router.get("/{library_name}/errored-file", dependencies=[Depends(verify_session)])
async def get_errored_files(
    library_name: str,
    library_service: "LibraryFacade" = Depends(get_library_service),
) -> ErroredFilesResponse:
    """Get errored files for a library."""
    try:
        library = await _resolve_library(library_service, library_name)
        result = await asyncio.to_thread(library_service.get_errored_files, library)
        return ErroredFilesResponse(
            files=[
                ErroredFileItemResponse(
                    file_id=f["file_id"],
                    path=f["path"],
                    duration_seconds=f["duration_seconds"],
                    artist=f["artist"],
                    title=f["title"],
                )
                for f in result["files"]
            ],
            total=result["total"],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"[Web API] Error getting errored files for library {decode_library_name(library_name)}")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get errored files")) from e


@router.post("/{library_name}/retry-errored", dependencies=[Depends(verify_session)])
async def retry_errored_files(
    library_name: str,
    request: RetryErroredRequest | None = None,
    library_service: "LibraryFacade" = Depends(get_library_service),
) -> RetryErroredResponse:
    """Retry errored songs by clearing their errored state and re-queuing for tagging."""
    try:
        library = await _resolve_library(library_service, library_name)
        song_locators = (
            await asyncio.gather(*(resolve_song_locator(library_service, fid) for fid in request.file_ids))
            if request and request.file_ids
            else None
        )
        result = await asyncio.to_thread(library_service.retry_errored_songs, library, songs=song_locators)
        return RetryErroredResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"[Web API] Error retrying errored files for library {decode_library_name(library_name)}")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to retry errored files"),
        ) from e


class PlayLinkResponse(BaseModel):
    """A signed, expiring URL the browser's audio player can stream directly."""

    url: str
    expires_at: int


@router.get("/file/{file_id}/play-link", dependencies=[Depends(verify_session)])
async def get_play_link(
    file_id: str,
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
) -> PlayLinkResponse:
    """A link that streams this song for the next few hours without the session header."""
    song = await resolve_song_locator(library_service, file_id)
    try:
        await asyncio.to_thread(library_service.audio_file, song)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    expires, signature = sign_play_link(file_id)
    return PlayLinkResponse(
        url=f"/api/web/library/file/{file_id}/audio?exp={expires}&sig={signature}", expires_at=expires
    )


@router.get("/file/{file_id}/audio", dependencies=[Depends(verify_play_link)], response_class=FileResponse)
async def stream_audio(
    file_id: str,
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
) -> FileResponse:
    """Stream the song's file, with seeking (HTTP range requests). Authorised by a play link."""
    song = await resolve_song_locator(library_service, file_id)
    try:
        path, media_type = await asyncio.to_thread(library_service.audio_file, song)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    return FileResponse(path, media_type=media_type)
