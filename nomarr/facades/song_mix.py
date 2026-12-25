"""Song path and song alchemy: playlists made by moving through one backbone's sound space."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

from nomarr.components.navidrome.artist_rerank_comp import DEFAULT_ARTIST_REPEAT_STEP
from nomarr.components.navidrome.descriptor_match_comp import resolve_seed_descriptor_to_file
from nomarr.helpers.constants.song_mix import SONG_ALCHEMY_DEFAULT_COUNT, SONG_PATH_DEFAULT_LENGTH
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.season_windows_helper import kept_out_seasons
from nomarr.helpers.song_locator_codec import SongLocatorFormatError, decode_song_locator
from nomarr.workflows.song_mix import SongMixResult, SongMixSeedError, find_song_alchemy, find_song_path

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService


__all__ = [
    "SearchableBackbone",
    "SongMixFacade",
    "SongMixResult",
    "SongMixSeedError",
    "SongMixUnavailableError",
    "SongNotFoundError",
]


class SongMixUnavailableError(RuntimeError):
    """The backbone has no vector index to search yet."""


class SongNotFoundError(ValueError):
    """A song descriptor resolves to no analysed song."""


@dataclass(frozen=True)
class SearchableBackbone:
    """A backbone a mix can be made with, and how many songs it covers."""

    backbone_id: str
    songs: int


class SongMixFacade:
    """Song path and song alchemy over the stored embeddings and their vector index."""

    def __init__(
        self,
        db: Database,
        config_service: ConfigService,
        talk_songs: Callable[[], frozenset[SongIdentity]] = lambda: frozenset(),
    ) -> None:
        self._db = db
        self._config = config_service
        self._talk_songs = talk_songs

    def default_backbone(self) -> str:
        """The backbone used when a request names none (the personal-mix backbone setting)."""
        return str(self._config.get("pp_backbone_id", "effnet"))

    def backbones(self) -> list[SearchableBackbone]:
        """Backbones that have cold vectors and a vector index, with their song counts."""
        found = []
        for backbone_id in self._db.ml.list_vector_collection_names():
            songs = self._db.ml.embedding_counts(backbone_id).cold_count
            if songs > 0 and self._db.ml.has_vector_index(backbone_id):
                found.append(SearchableBackbone(backbone_id=backbone_id, songs=songs))
        return found

    def _backbone(self, backbone_id: str | None) -> str:
        chosen = backbone_id or self.default_backbone()
        if chosen not in self._db.ml.list_vector_collection_names():
            msg = f"Unknown backbone '{chosen}'."
            raise ValueError(msg)
        if not self._db.ml.has_vector_index(chosen):
            msg = f"No vector index available for backbone '{chosen}'."
            raise SongMixUnavailableError(msg)
        return chosen

    def _share(self) -> float:
        return float(self._config.get("pp_artist_repeat_step", DEFAULT_ARTIST_REPEAT_STEP))

    def path(
        self,
        start: SongIdentity,
        end: SongIdentity,
        length: int | None = None,
        backbone_id: str | None = None,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SongMixResult]:
        """The song path from *start* to *end* (web UI); *seasonal_songs* as in :func:`find_song_path`.

        Raises:
            SongMixUnavailableError: the backbone has no index.
            ValueError: unknown backbone, bad length, same start and end, a song without a vector,
                or too few songs near the way.

        """
        return find_song_path(
            start,
            end,
            length if length is not None else SONG_PATH_DEFAULT_LENGTH,
            self._backbone(backbone_id),
            self._db,
            self._share(),
            kept_out_seasons(self._config.get("seasonal_kept_out"), seasonal_songs),
            self._talk_songs(),
        )

    def alchemy(
        self,
        added: Sequence[tuple[SongIdentity, float]],
        subtracted: Sequence[tuple[SongIdentity, float]],
        count: int | None = None,
        backbone_id: str | None = None,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SongMixResult]:
        """The song alchemy mix (web UI); refusals as for :meth:`path`."""
        return find_song_alchemy(
            added,
            subtracted,
            count if count is not None else SONG_ALCHEMY_DEFAULT_COUNT,
            self._backbone(backbone_id),
            self._db,
            self._share(),
            kept_out_seasons(self._config.get("seasonal_kept_out"), seasonal_songs),
            self._talk_songs(),
        )

    def _locate(self, descriptor: dict[str, object]) -> SongIdentity:
        token, _status = resolve_seed_descriptor_to_file(self._db, cast("TrackDescriptor", descriptor))
        if token is None:
            msg = "A song descriptor could not be resolved to an analyzed Nomarr track."
            raise SongNotFoundError(msg)
        try:
            payload = decode_song_locator(token)
        except SongLocatorFormatError:
            msg = "A song descriptor resolved to a malformed SongLocator token."
            raise SongNotFoundError(msg) from None
        return SongIdentity(library=LibraryIdentity(library_uuid=payload.library_uuid), normalized_path=payload.path)

    def path_for_descriptors(
        self,
        start: dict[str, object],
        end: dict[str, object],
        length: int | None = None,
        backbone_id: str | None = None,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SongMixResult]:
        """The song path between two portable descriptors (Navidrome plugin)."""
        return self.path(self._locate(start), self._locate(end), length, backbone_id, seasonal_songs)

    def alchemy_for_descriptors(
        self,
        added: Sequence[tuple[dict[str, object], float]],
        subtracted: Sequence[tuple[dict[str, object], float]],
        count: int | None = None,
        backbone_id: str | None = None,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SongMixResult]:
        """The song alchemy mix for portable descriptors (Navidrome plugin)."""
        return self.alchemy(
            [(self._locate(d), w) for d, w in added],
            [(self._locate(d), w) for d, w in subtracted],
            count,
            backbone_id,
            seasonal_songs,
        )
