"""Library map (Explore): the whole library as points on a plane or in space, coloured by mood or genre family.

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from nomarr.facades.library_map import (  # FastAPI resolves Annotated[...] at route registration
    LibraryMapFacade,
    MapNotReadyError,
    MapRevisionError,
)
from nomarr.helpers.library_map_codec_helper import encode_bytes, quantise_column
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.library_map_types import (
    LibraryMapBuildRequest,
    LibraryMapBuildStarted,
    LibraryMapFamily,
    LibraryMapGenreColours,
    LibraryMapMood,
    LibraryMapMoodColours,
    LibraryMapMoods,
    LibraryMapPoints,
    LibraryMapSong,
    LibraryMapSongs,
    LibraryMapSongsRequest,
    LibraryMapSpace,
    LibraryMapStatus,
    LibraryMapStrongestMood,
)
from nomarr.interfaces.api.web.dependencies import get_library_map_service

router = APIRouter(prefix="/library-map", tags=["Library map"])

Service = Annotated[LibraryMapFacade, Depends(get_library_map_service)]
Backbone = Annotated[str | None, Query(description="Defaults to the backbone the similarity features use")]


@router.get("/status", dependencies=[Depends(verify_session)])
async def library_map_status(service: Service, backbone: Backbone = None) -> LibraryMapStatus:
    """State of the map (ready, how current, building, failed); starts the build or placement it needs."""
    return LibraryMapStatus(**await asyncio.to_thread(service.status, backbone))


@router.post("/build", dependencies=[Depends(verify_session)])
async def library_map_build(body: LibraryMapBuildRequest, service: Service) -> LibraryMapBuildStarted:
    """Build the map now (it also builds itself when missing, and rebuilds after enough of the library changed)."""
    params = {} if body.edge_clip is None else {"edge_clip": body.edge_clip}
    try:
        started = await asyncio.to_thread(service.rebuild, body.backbone, body.algorithm, params)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return LibraryMapBuildStarted(started=started)


@router.get("/points", dependencies=[Depends(verify_session)])
async def library_map_points(service: Service, backbone: Backbone = None) -> LibraryMapPoints:
    """Every point's x and y (columns of base64 uint16), in one fixed order named by the token."""
    try:
        points = await asyncio.to_thread(service.points, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return LibraryMapPoints(
        token=points.token, count=len(points.x), x=quantise_column(points.x), y=quantise_column(points.y)
    )


@router.get("/space", dependencies=[Depends(verify_session)])
async def library_map_space(service: Service, backbone: Backbone = None) -> LibraryMapSpace:
    """Every point's place in the map that can be turned (columns of base64 uint16), in the order of ``/points``."""
    try:
        space = await asyncio.to_thread(service.space, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    x, y, z = (quantise_column(column) for column in space.places.T)
    return LibraryMapSpace(token=space.token, count=len(space.places), x=x, y=y, z=z)


@router.get("/moods", dependencies=[Depends(verify_session)])
async def library_map_moods(service: Service, backbone: Backbone = None) -> LibraryMapMoods:
    """The moods songs carry, most common first."""
    try:
        moods = await asyncio.to_thread(service.moods, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return LibraryMapMoods(moods=[LibraryMapMood(name=name, count=count) for name, count in moods])


@router.get("/colours/strongest-mood", dependencies=[Depends(verify_session)])
async def library_map_strongest_mood(service: Service, backbone: Backbone = None) -> LibraryMapStrongestMood:
    """The mood each point has most of compared with the rest of the library, and how pronounced it is."""
    try:
        token, colours = await asyncio.to_thread(service.strongest_mood_colours, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return LibraryMapStrongestMood(
        token=token,
        moods=[LibraryMapMood(name=n, count=c) for n, c in zip(colours.moods, colours.counts, strict=True)],
        codes=encode_bytes(colours.codes),
        strength=encode_bytes(colours.strength),
    )


@router.get("/colours/genre", dependencies=[Depends(verify_session)])
async def library_map_genre_colours(service: Service, backbone: Backbone = None) -> LibraryMapGenreColours:
    """The genre family of every point (codes into the family list)."""
    try:
        token, colours = await asyncio.to_thread(service.genre_colours, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return LibraryMapGenreColours(
        token=token,
        families=[LibraryMapFamily(name=n, count=c) for n, c in zip(colours.families, colours.counts, strict=True)],
        codes=encode_bytes(colours.codes),
    )


@router.get("/colours/mood", dependencies=[Depends(verify_session)])
async def library_map_mood_colours(
    service: Service, mood: Annotated[str, Query(min_length=1)], backbone: Backbone = None
) -> LibraryMapMoodColours:
    """The strongest tier each point reaches for one mood (0 none, 1 loose, 2 regular, 3 strict)."""
    try:
        token, colours = await asyncio.to_thread(service.mood_colours, mood, backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    return LibraryMapMoodColours(
        token=token, mood=colours.mood, carriers=colours.carriers, tiers=encode_bytes(colours.tiers)
    )


@router.post("/songs", dependencies=[Depends(verify_session)])
async def library_map_songs(body: LibraryMapSongsRequest, service: Service) -> LibraryMapSongs:
    """The songs at some points of the map drawn under ``token``; 409 when the map changed since."""
    try:
        found = await asyncio.to_thread(service.songs, body.token, body.indices, body.backbone)
    except MapNotReadyError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except MapRevisionError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return LibraryMapSongs(
        songs=[
            LibraryMapSong(index=s.index, file_id=s.file_id, title=s.title, artist=s.artist, album=s.album)
            for s in found
        ]
    )
