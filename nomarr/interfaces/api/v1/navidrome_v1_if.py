"""Navidrome v1 API endpoints for integration use.

Routes: /v1/navidrome/similar-track, /v1/navidrome/playlist/generate, /v1/navidrome/enroll.
Auth: the API key or an enrolled plugin credential (verify_navidrome_access);
/enroll is authorised by its one-time code alone.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from nomarr.facades.keys import KeyFacade  # noqa: TC001  # FastAPI resolves Annotated[...] at route registration
from nomarr.facades.navidrome import (
    NavidromeFacade,  # noqa: TC001  # FastAPI resolves Annotated[...] at route registration
)
from nomarr.helpers.dto.navidrome_dto import TrackPlayData
from nomarr.helpers.exceptions import MisconfiguredError
from nomarr.interfaces.api.auth import get_key_service, verify_navidrome_access
from nomarr.interfaces.api.web.dependencies import get_navidrome_service

if TYPE_CHECKING:
    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor

logger = logging.getLogger(__name__)

router = APIRouter(tags=["navidrome"], prefix="/v1/navidrome")


class SimilarTracksRequest(BaseModel):
    """Request body for similar tracks endpoint."""

    seed: SeedTrackDescriptor
    count: int = Field(default=50, ge=1, le=500)
    backbone_id: str = "effnet"


class SeedTrackDescriptor(BaseModel):
    """Portable track descriptor used for plugin-side Navidrome resolution."""

    title: str = ""
    artist: str
    album: str = ""
    album_artist: str = ""
    duration_ms: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    year: int | None = None
    nomarr_file_key: str | None = None


class SongDescriptor(SeedTrackDescriptor):
    """Portable descriptor plus similarity score."""

    score: float


class SimilarTracksResponse(BaseModel):
    """Response for similar tracks endpoint."""

    songs: list[SongDescriptor]


@router.post("/similar-track", dependencies=[Depends(verify_navidrome_access)])
async def navidrome_similar_tracks(
    body: SimilarTracksRequest,
    svc: Annotated[NavidromeFacade, Depends(get_navidrome_service)],
) -> SimilarTracksResponse:
    """Find tracks similar to a Navidrome song via vector ANN search."""
    logger.info(
        "[navidrome] similar-track request: title=%r artist=%r count=%d backbone=%s",
        body.seed.title,
        body.seed.artist,
        body.count,
        body.backbone_id,
    )
    try:
        results = svc.get_similar_tracks(
            seed_descriptor=body.seed.model_dump(),
            count=body.count,
            backbone_id=body.backbone_id,
        )
    except ValueError as exc:
        logger.warning(
            "[navidrome] similar-track seed unresolved: title=%r artist=%r error=%s",
            body.seed.title,
            body.seed.artist,
            exc,
        )
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception:
        logger.exception(
            "[navidrome] similar-track unexpected error: title=%r artist=%r",
            body.seed.title,
            body.seed.artist,
        )
        raise

    return SimilarTracksResponse(
        songs=[
            SongDescriptor(
                title=r["title"],
                artist=r["artist"],
                album=r["album"],
                album_artist=r["album_artist"],
                duration_ms=r["duration_ms"],
                track_number=r["track_number"],
                disc_number=r["disc_number"],
                year=r["year"],
                nomarr_file_key=r["nomarr_file_key"],
                score=r["score"],
            )
            for r in results
        ],
    )


class TrackPlayInput(BaseModel):
    """Play history entry provided by the Navidrome plugin.

    The played track is given either as ``file_id``, the opaque ``nom1``
    SongLocator token from a prior ``nomarr_file_key``, or as ``track``, a
    portable descriptor that Nomarr resolves to a token. Entries whose
    descriptor resolves to no single song are dropped.
    """

    file_id: str | None = None
    track: SeedTrackDescriptor | None = None
    playcount: int = Field(ge=0)
    last_played: int | None = None

    @model_validator(mode="after")
    def _needs_track_reference(self) -> TrackPlayInput:
        if self.file_id is None and self.track is None:
            msg = "each top_plays entry needs file_id or track"
            raise ValueError(msg)
        return self


class GeneratePlaylistsRequest(BaseModel):
    """Request body for personal playlist generation."""

    user_id: str
    top_plays: list[TrackPlayInput]
    max_songs: int | None = Field(default=None, ge=1)
    enabled_types: list[str] | None = None
    min_songs: int | None = Field(default=None, ge=1)
    max_genre_playlists: int | None = Field(default=None, ge=1, le=25)


class PlaylistResultResponse(BaseModel):
    """A single generated playlist in the response."""

    playlist_type: str
    playlist_name: str
    songs: list[SeedTrackDescriptor]
    track_count: int


class GeneratePlaylistsResponse(BaseModel):
    """Response for personal playlist generation."""

    status: str = "ok"
    message: str = ""
    playlists: list[PlaylistResultResponse]


@router.post("/playlist/generate", dependencies=[Depends(verify_navidrome_access)])
async def navidrome_generate_playlists(
    body: GeneratePlaylistsRequest,
    svc: Annotated[NavidromeFacade, Depends(get_navidrome_service)],
) -> GeneratePlaylistsResponse:
    """Generate personal playlists for a Navidrome user.

    Accepts play history from the plugin as ``top_plays`` and returns
    portable track descriptors the plugin resolves to Navidrome mediafile IDs.
    """
    # Convert Pydantic models to TrackPlayData TypedDicts, resolving
    # descriptor-only plays to locator tokens.
    top_plays: list[TrackPlayData] = []
    unresolved = 0
    for p in body.top_plays:
        file_id = p.file_id
        if file_id is None and p.track is not None:
            file_id = svc.resolve_descriptor_to_token(cast("TrackDescriptor", p.track.model_dump()))
        if file_id is None:
            unresolved += 1
            continue
        top_plays.append(TrackPlayData(file_id=file_id, playcount=p.playcount, last_played=p.last_played))

    logger.info(
        "[navidrome] playlist/generate request: user_id=%s top_plays=%d unresolved=%d enabled_types=%s max_songs=%s",
        body.user_id,
        len(top_plays),
        unresolved,
        body.enabled_types,
        body.max_songs,
    )
    try:
        result = svc.generate_playlists(
            user_id=body.user_id,
            top_plays=top_plays,
            enabled_types=body.enabled_types,
            max_songs=body.max_songs,
            min_songs=body.min_songs,
            max_genre_playlists=body.max_genre_playlists,
        )
    except MisconfiguredError as exc:
        raise HTTPException(
            status_code=422,
            detail={"status": "misconfigured", "message": str(exc)},
        ) from exc

    if result.status == "misconfigured":
        raise HTTPException(
            status_code=422,
            detail={"status": result.status, "message": result.message},
        )

    if result.status == "no_data":
        return GeneratePlaylistsResponse(
            status=result.status,
            message=result.message,
            playlists=[],
        )

    # Resolve internal file_ids to portable descriptors for plugin-side
    # Navidrome mediafile-ID resolution.
    all_file_ids = list({fid for playlist in result.playlists for fid in playlist["file_ids"]})
    descriptor_map: dict[str, TrackDescriptor] = svc.resolve_files_to_descriptors(all_file_ids) if all_file_ids else {}

    return GeneratePlaylistsResponse(
        status=result.status,
        message=result.message,
        playlists=[
            PlaylistResultResponse(
                playlist_type=playlist["playlist_type"],
                playlist_name=playlist["playlist_name"],
                songs=[
                    SeedTrackDescriptor(**descriptor_map[fid]) for fid in playlist["file_ids"] if fid in descriptor_map
                ],
                track_count=len([fid for fid in playlist["file_ids"] if fid in descriptor_map]),
            )
            for playlist in result.playlists
        ],
    )


class EnrolRequest(BaseModel):
    """A plugin trading a one-time enrolment code for its own credential."""

    code: str = Field(min_length=8, max_length=200)
    name: str = Field(default="navidrome", max_length=80)


class EnrolResponse(BaseModel):
    """The plugin's credential, plus the Cloudflare Access token when Nomarr has one."""

    client_id: str
    credential: str
    cf_access_client_id: str | None = None
    cf_access_client_secret: str | None = None


@router.post("/enroll")
async def navidrome_enroll(
    body: EnrolRequest,
    keys: Annotated[KeyFacade, Depends(get_key_service)],
) -> EnrolResponse:
    """Spend a one-time enrolment code and issue a plugin credential.

    No other auth: the code (random, single use, 15 minutes) is the authorisation,
    so this path can sit outside Cloudflare Access.
    """
    enrolment = keys.enrol_navidrome_client(body.code, body.name)
    if enrolment is None:
        raise HTTPException(status_code=403, detail="Enrolment code unknown, used or expired")
    return EnrolResponse(
        client_id=enrolment.client_id,
        credential=enrolment.credential,
        cf_access_client_id=enrolment.cf_access_client_id,
        cf_access_client_secret=enrolment.cf_access_client_secret,
    )
