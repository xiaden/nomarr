"""Navidrome v1 API endpoints for integration use.

Routes: /v1/navidrome/similar-track, /v1/navidrome/mood-mix, /v1/navidrome/playlist/generate, /v1/navidrome/enroll.
Auth: the API key or an enrolled plugin credential (verify_navidrome_access);
/enroll is authorised by its one-time code alone.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from nomarr.facades.keys import KeyFacade  # noqa: TC001  # FastAPI resolves Annotated[...] at route registration
from nomarr.facades.mood_mix import (
    MoodMixFacade,  # FastAPI resolves Annotated[...] at route registration
    MoodMixUnavailableError,
)
from nomarr.facades.navidrome import (
    NavidromeFacade,  # noqa: TC001  # FastAPI resolves Annotated[...] at route registration
)
from nomarr.helpers.constants import PLAYLIST_TOP_PLAYS
from nomarr.helpers.constants.navidrome_limits import GENRE_PLAYLISTS_MAX
from nomarr.helpers.dto.navidrome_dto import TrackPlayData
from nomarr.helpers.exceptions import MisconfiguredError
from nomarr.helpers.request_throttle import FailureThrottle, client_key, trusted_proxies
from nomarr.helpers.time_helper import now_s
from nomarr.interfaces.api.auth import get_key_service, verify_navidrome_access
from nomarr.interfaces.api.web.dependencies import get_mood_mix_service, get_navidrome_service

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


class PlayedTrack(BaseModel):
    """A track the user played, as the plugin describes it: only what Nomarr matches on."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    artist: str = Field(min_length=1)
    album: str = ""
    album_artist: str = ""
    duration_ms: int | None = None
    track_number: int | None = None
    disc_number: int | None = None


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
        results = await asyncio.to_thread(
            svc.get_similar_tracks,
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


class MoodHistoryInput(BaseModel):
    """One played track for a history-seeded mood mix.

    ``play_times`` holds its plays of the last 28 days (unix seconds); ``playcount`` its plays over the year.
    """

    track: PlayedTrack
    play_times: list[float] = Field(default_factory=list, max_length=10_000)
    playcount: int = Field(default=0, ge=0)


class MoodMixRequest(BaseModel):
    """Request body for the mood mix endpoint: a single ``seed``, or the user's listening ``history``."""

    seed: SeedTrackDescriptor | None = None
    history: list[MoodHistoryInput] | None = Field(default=None, max_length=5_000)
    now: float | None = None
    mood: Literal["happy", "sad", "aggressive", "relaxed", "party", "danceable"]
    count: int = Field(default=50, ge=1, le=100)

    @model_validator(mode="after")
    def _one_seed_source(self) -> MoodMixRequest:
        if (self.seed is None) == (self.history is None):
            msg = "Give exactly one of seed or history."
            raise ValueError(msg)
        return self


class MoodMixResponse(SimilarTracksResponse):
    """Mood mix songs; for a history-seeded mix also the chosen seed and the window (days) that chose it."""

    seed: SeedTrackDescriptor | None = None
    window_days: int | None = None


@router.post("/mood-mix", dependencies=[Depends(verify_navidrome_access)])
async def navidrome_mood_mix(
    body: MoodMixRequest,
    svc: Annotated[MoodMixFacade, Depends(get_mood_mix_service)],
) -> MoodMixResponse:
    """Songs carrying a mood whose kind of it is closest to the seed's ("happy, but the same happy").

    With ``history`` the seed is the weighted medoid of the user's recent plays that carry the mood
    (``mood_seed_comp``); 404 when none was played in the last year.
    """
    if body.history is not None:
        logger.info(
            "[navidrome] mood-mix request: history=%d tracks mood=%s count=%d", len(body.history), body.mood, body.count
        )
        history = [
            {
                "track": cast("dict[str, object]", entry.track.model_dump()),
                "play_times": entry.play_times,
                "playcount": entry.playcount,
            }
            for entry in body.history
        ]
        now = body.now if body.now is not None else float(now_s().value)
        try:
            mix = await asyncio.to_thread(svc.mix_for_history, history, body.mood, body.count, now)
        except MoodMixUnavailableError as exc:
            logger.warning("[navidrome] mood-mix unavailable: %s", exc)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            logger.info("[navidrome] mood-mix has no history seed: %s", exc)
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return MoodMixResponse(
            songs=[SongDescriptor(**r) for r in mix["songs"]],
            seed=SeedTrackDescriptor(**mix["seed"]) if mix["seed"] is not None else None,
            window_days=mix["window_days"],
        )

    seed = cast("SeedTrackDescriptor", body.seed)
    logger.info(
        "[navidrome] mood-mix request: title=%r artist=%r mood=%s count=%d",
        seed.title,
        seed.artist,
        body.mood,
        body.count,
    )
    try:
        results = await asyncio.to_thread(svc.mix_for_descriptor, seed.model_dump(), body.mood, body.count)
    except MoodMixUnavailableError as exc:
        logger.warning("[navidrome] mood-mix unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.warning(
            "[navidrome] mood-mix seed unresolved: title=%r artist=%r error=%s", seed.title, seed.artist, exc
        )
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return MoodMixResponse(songs=[SongDescriptor(**r) for r in results])


class Play(BaseModel):
    """One play from the plugin: the played track and how often and when it was played."""

    model_config = ConfigDict(extra="forbid")

    track: PlayedTrack
    playcount: int = Field(ge=1)
    last_played: int = Field(description="Unix time of the last play, in seconds.")


class GeneratePlaylistsRequest(BaseModel):
    """Request body for personal playlist generation: one playlist type from the user's ranked plays."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    playlist_type: Literal["familiar", "discovery", "hidden_gems", "universal", "genre"]
    plays: list[Play] = Field(max_length=PLAYLIST_TOP_PLAYS, description="Most played first.")
    max_songs: int | None = Field(default=None, ge=1)
    min_songs: int | None = Field(default=None, ge=1)
    max_genre_playlists: int | None = Field(default=None, ge=1, le=GENRE_PLAYLISTS_MAX)

    @model_validator(mode="after")
    def _genre_cap_needs_genre(self) -> GeneratePlaylistsRequest:
        if self.max_genre_playlists is not None and self.playlist_type != "genre":
            msg = "max_genre_playlists only applies to playlist_type 'genre'"
            raise ValueError(msg)
        return self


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
    missing_songs: int
    playlists: list[PlaylistResultResponse]


@router.post("/playlist/generate", dependencies=[Depends(verify_navidrome_access)])
async def navidrome_generate_playlists(
    body: GeneratePlaylistsRequest,
    svc: Annotated[NavidromeFacade, Depends(get_navidrome_service)],
) -> GeneratePlaylistsResponse:
    """Generate personal playlists for a Navidrome user.

    Accepts the plugin's ranked ``plays`` and one ``playlist_type`` and returns
    portable track descriptors the plugin resolves to Navidrome mediafile IDs.
    """
    # Plays resolve to song tokens in request order; plays matching no song are counted, not sent on.
    tokens = await asyncio.to_thread(
        svc.resolve_descriptors_to_tokens, [cast("TrackDescriptor", p.track.model_dump()) for p in body.plays]
    )
    top_plays: list[TrackPlayData] = []
    missing_songs = 0
    for p, token in zip(body.plays, tokens, strict=True):
        if token is None:
            missing_songs += 1
            continue
        # The API takes seconds (Navidrome's scrobble time); the workflows weigh recency in ms.
        top_plays.append(TrackPlayData(file_id=token, playcount=p.playcount, last_played=p.last_played * 1000))

    logger.info(
        "[navidrome] playlist/generate request: user_id=%s plays=%d missing_songs=%d playlist_type=%s max_songs=%s",
        body.user_id,
        len(top_plays),
        missing_songs,
        body.playlist_type,
        body.max_songs,
    )
    try:
        result = await asyncio.to_thread(
            svc.generate_playlists,
            user_id=body.user_id,
            top_plays=top_plays,
            enabled_types=[body.playlist_type],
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
            missing_songs=missing_songs,
            playlists=[],
        )

    # Resolve internal file_ids to portable descriptors for plugin-side
    # Navidrome mediafile-ID resolution.
    all_file_ids = list({fid for playlist in result.playlists for fid in playlist["file_ids"]})
    descriptor_map: dict[str, TrackDescriptor] = {}
    if all_file_ids:
        resolution = await asyncio.to_thread(svc.resolve_files_to_descriptors, all_file_ids)
        descriptor_map = resolution.descriptors
        if resolution.missing_songs or resolution.refused_songs:
            # Songs removed between generation and resolution: the lists leave them out.
            logger.warning(
                "[Navidrome v1] Generated playlists left out %d songs no longer in the library and %d malformed tokens",
                resolution.missing_songs,
                resolution.refused_songs,
            )

    return GeneratePlaylistsResponse(
        status=result.status,
        message=result.message,
        missing_songs=missing_songs,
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


_enrol_throttle = FailureThrottle(limit=5, window_s=60.0)


@router.post("/enroll")
async def navidrome_enroll(
    body: EnrolRequest,
    http_request: Request,
    keys: Annotated[KeyFacade, Depends(get_key_service)],
) -> EnrolResponse:
    """Spend a one-time enrolment code and issue a plugin credential.

    No other auth: the code (random, single use, 15 minutes) is the authorisation,
    so this path can sit outside Cloudflare Access.
    """
    client = client_key(
        http_request.client.host if http_request.client else None,
        http_request.headers.get("x-forwarded-for"),
        trusted_proxies(),
    )
    wait = _enrol_throttle.retry_after(client)
    if wait:
        raise HTTPException(status_code=429, detail="Too many failed attempts", headers={"Retry-After": str(wait)})
    enrolment = keys.enrol_navidrome_client(body.code, body.name)
    if enrolment is None:
        _enrol_throttle.record_failure(client)
        raise HTTPException(status_code=403, detail="Enrolment code unknown, used or expired")
    return EnrolResponse(
        client_id=enrolment.client_id,
        credential=enrolment.credential,
        cf_access_client_id=enrolment.cf_access_client_id,
        cf_access_client_secret=enrolment.cf_access_client_secret,
    )
