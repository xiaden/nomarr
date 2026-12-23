"""Metadata entity API endpoints for web UI (session-authenticated).

Routes: /api/web/metadata/*
Provides entity listing, song-entity relationships, and traversal queries
for the web frontend using session authentication.
"""

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from nomarr.facades.metadata import MetadataFacade
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.metadata_types import (
    EntityCountsResponse,
    EntityListResponse,
    EntityResponse,
    SongListResponse,
)
from nomarr.interfaces.api.web.dependencies import get_metadata_service

# Router instance (will be included under /api/web/metadata)
router = APIRouter(tags=["metadata"], prefix="/metadata")

# Type alias for entity collection names
EntityCollection = Literal["artist", "album", "label", "genre", "year"]


@router.get("/count", dependencies=[Depends(verify_session)])
async def get_entity_counts(
    metadata_service: Annotated[MetadataFacade, Depends(get_metadata_service)],
) -> EntityCountsResponse:
    """Get total counts for all entity collections (artists, albums, etc.)."""
    counts = await asyncio.to_thread(metadata_service.get_entity_counts)
    return EntityCountsResponse(**counts)


@router.get("/{collection}", dependencies=[Depends(verify_session)])
async def list_entities(
    collection: EntityCollection,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(description="Substring search on display_name")] = None,
    metadata_service: MetadataFacade = Depends(get_metadata_service),
) -> EntityListResponse:
    """List entities from a collection (artist, album, label, genre, year)."""
    result = await asyncio.to_thread(
        metadata_service.list_entities, collection, limit=limit, offset=offset, search=search
    )
    return EntityListResponse.from_dto(result)


# Entity ids are tag values and may contain "/" (AC/DC), so they are ":path" parameters.
# A ":path" parameter backtracks, so the routes with a fixed suffix are declared first.


@router.get("/album/{album_id:path}/artist", dependencies=[Depends(verify_session)])
async def list_artists_for_album(
    album_id: str,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    metadata_service: MetadataFacade = Depends(get_metadata_service),
) -> list[EntityResponse]:
    """List artists for an album via traversal (album→songs→artists).

    Returns deduplicated artists sorted by display_name.
    """
    artists = await asyncio.to_thread(metadata_service.list_artists_for_album, album_id, limit=limit)
    return [EntityResponse.from_dto(a) for a in artists]


@router.get("/artist/{artist_id:path}/album", dependencies=[Depends(verify_session)])
async def list_albums_for_artist(
    artist_id: str,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    metadata_service: MetadataFacade = Depends(get_metadata_service),
) -> list[EntityResponse]:
    """List albums for an artist via traversal (artist→songs→albums).

    Returns deduplicated albums sorted by display_name.
    Traversal album results currently omit song counts.
    """
    albums = await asyncio.to_thread(metadata_service.list_albums_for_artist, artist_id, limit=limit)
    return [EntityResponse.from_dto(a) for a in albums]


@router.get("/{collection}/{entity_id:path}/song", dependencies=[Depends(verify_session)])
async def list_songs_for_entity(
    collection: EntityCollection,  # FastAPI path param name is part of the URL contract
    entity_id: str,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    metadata_service: MetadataFacade = Depends(get_metadata_service),
) -> SongListResponse:
    """List songs connected to an entity.

    Example: GET /metadata/artist/Metallica/song
    Returns all songs where this artist is the primary credited artist.
    """
    result = await asyncio.to_thread(
        metadata_service.list_songs_for_entity, collection, entity_id, limit=limit, offset=offset
    )
    return SongListResponse.from_dto(result)


@router.get("/{collection}/{entity_id:path}", dependencies=[Depends(verify_session)])
async def get_entity(
    collection: EntityCollection,  # FastAPI path param name is part of the URL contract
    entity_id: str,
    metadata_service: Annotated[MetadataFacade, Depends(get_metadata_service)],
) -> EntityResponse:
    """Get entity details by natural tag value.

    ``entity_id`` is URL-encoded by the client; ``collection`` selects the tag name.
    """
    entity = await asyncio.to_thread(metadata_service.get_entity, collection, entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail="Entity not found")
    return EntityResponse.from_dto(entity)
