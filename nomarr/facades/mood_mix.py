"""Mood mixes: songs with the same kind of a mood as a seed, for the Navidrome plugin and the web UI."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, cast

from nomarr.components.ml.segmentation.ml_mood_subspace_comp import MOODS
from nomarr.components.navidrome.artist_rerank_comp import DEFAULT_ARTIST_REPEAT_STEP
from nomarr.components.navidrome.descriptor_match_comp import resolve_seed_descriptor_to_file
from nomarr.components.navidrome.mood_seed_comp import DEFAULT_SEED_HALF_LIFE_DAYS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.season_windows_helper import kept_out_seasons
from nomarr.helpers.song_locator_codec import SongLocatorFormatError, decode_song_locator
from nomarr.workflows.mood_mix import MoodMixUnavailableError as _NoTagLabelError
from nomarr.workflows.mood_mix import find_mood_mix, find_mood_mix_from_history, find_strongest_mood_songs

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.components.ml.segmentation.ml_mood_subspace_comp import MoodSubspaceIndex
    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.section_index_svc import SectionIndexService
    from nomarr.workflows.mood_mix import MoodHistoryEntry, MoodMixFromHistory
    from nomarr.workflows.navidrome.find_similar_tracks_wf import SimilarTrackResult


class MoodMixUnavailableError(RuntimeError):
    """A mix cannot be made now: the index is not built, or the mood has no tag label to gate by."""


class MoodMixFacade:
    """Ranks songs by how alike their kind of a mood is to a seed's."""

    moods = MOODS

    def __init__(
        self,
        db: Database,
        sections: SectionIndexService,
        config_service: ConfigService | None = None,
        talk_songs: Callable[[], frozenset[SongIdentity]] = lambda: frozenset(),
    ) -> None:
        self._db = db
        self._sections = sections
        self._config_service = config_service
        self._talk_songs = talk_songs

    def _setting(self, key: str, default: float) -> float:
        if self._config_service is None:
            return default
        return float(self._config_service.get(key, default))

    def _artist_repeat_share(self) -> float:
        return self._setting("pp_artist_repeat_step", DEFAULT_ARTIST_REPEAT_STEP)

    def _kept_out(self, seasonal_songs: Literal["exclude", "include"]) -> tuple[str, ...]:
        setting = self._config_service.get("seasonal_kept_out") if self._config_service is not None else None
        return kept_out_seasons(setting, seasonal_songs)

    def mix_for_history(
        self,
        history: list[dict[str, object]],
        mood: str,
        count: int,
        now: float,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> MoodMixFromHistory:
        """The mix seeded from a user's recent plays of songs that carry *mood* (Navidrome plugin).

        Raises:
            MoodMixUnavailableError: the index is not built, or the mood has no registered tag label.
            ValueError: unknown mood, or no song carrying the mood was played in the last year.

        """
        index = self._index()
        try:
            return find_mood_mix_from_history(
                cast("list[MoodHistoryEntry]", history),
                mood,
                count,
                index,
                self._db,
                now=now,
                half_life_days=self._setting("mood_mix_half_life_days", DEFAULT_SEED_HALF_LIFE_DAYS),
                artist_repeat_share=self._artist_repeat_share(),
                kept_out=self._kept_out(seasonal_songs),
                talk=self._talk_songs(),
            )
        except _NoTagLabelError as error:
            raise MoodMixUnavailableError(str(error)) from error

    def _index(self) -> MoodSubspaceIndex:
        """The index to answer with; starts a background build when it is missing or out of date.

        Raises:
            MoodMixUnavailableError: there is no index yet (it is being built, or could not be).

        """
        index = self._sections.ensure_mood_subspace()
        if index is None:
            status = self._sections.mood_subspace_status()
            if status["building"]:
                msg = "The mood mix index is being built. Try again in a few minutes."
            elif status["gave_up"]:
                msg = f"The mood mix index could not be built ({status['error']}). Rebuild it from Settings -> Search indexes."
            else:
                msg = "The mood mix index is not built yet; it starts building when songs have been analysed."
            raise MoodMixUnavailableError(msg)
        return index

    def ready(self) -> bool:
        """Whether the mood subspace index is built."""
        return self._sections.mood_subspace_ready()

    def status(self) -> dict[str, Any]:
        """The mood mix index's state (ready, stale, building, failed); starts no build."""
        return self._sections.mood_subspace_status()

    def rebuild(self) -> bool:
        """Start building the mood mix index now; False if a build is already running."""
        return self._sections.start_build(subspace_only=True)

    def mix_for_locator(
        self, seed: SongIdentity, mood: str, count: int, seasonal_songs: Literal["exclude", "include"] = "exclude"
    ) -> list[SimilarTrackResult]:
        """The mix for a seed given by locator (web UI).

        Raises:
            MoodMixUnavailableError: the index is not built, or the mood has no registered tag label.
            ValueError: unknown mood, or the seed is not in the index.

        """
        index = self._index()
        try:
            return find_mood_mix(
                seed,
                mood,
                count,
                index,
                self._db,
                self._artist_repeat_share(),
                kept_out=self._kept_out(seasonal_songs),
                talk=self._talk_songs(),
            )
        except _NoTagLabelError as error:
            raise MoodMixUnavailableError(str(error)) from error

    def strongest_songs(
        self, mood: str, count: int, seasonal_songs: Literal["exclude", "include"] = "exclude"
    ) -> list[TrackDescriptor]:
        """Songs that have the most of *mood*, drawn at random (web UI). Needs no index.

        Raises:
            MoodMixUnavailableError: the mood has no registered tag label.
            ValueError: unknown mood.

        """
        try:
            return find_strongest_mood_songs(
                mood,
                count,
                self._db,
                self._artist_repeat_share(),
                self._kept_out(seasonal_songs),
                talk=self._talk_songs(),
            )
        except _NoTagLabelError as error:
            raise MoodMixUnavailableError(str(error)) from error

    def mix_for_descriptor(
        self,
        seed_descriptor: dict[str, object],
        mood: str,
        count: int,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SimilarTrackResult]:
        """The mix for a portable seed descriptor (Navidrome plugin).

        Raises:
            MoodMixUnavailableError: the index is not built, or the mood has no registered tag label.
            ValueError: unknown mood, unresolvable seed, or the seed is not in the index.

        """
        if mood not in MOODS:
            msg = f"Unknown mood {mood!r}; expected one of {', '.join(MOODS)}."
            raise ValueError(msg)
        token, _status = resolve_seed_descriptor_to_file(self._db, cast("TrackDescriptor", seed_descriptor))
        if token is None:
            msg = "Seed descriptor could not be resolved to an analyzed Nomarr track."
            raise ValueError(msg)
        try:
            payload = decode_song_locator(token)
        except SongLocatorFormatError:
            msg = "Seed descriptor resolved to a malformed SongLocator token."
            raise ValueError(msg) from None
        seed = SongIdentity(library=LibraryIdentity(library_uuid=payload.library_uuid), normalized_path=payload.path)
        return self.mix_for_locator(seed, mood, count, seasonal_songs)
