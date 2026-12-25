"""SongMixFacade: backbone choice and the refusals that come before any search."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.song_mix import SongMixFacade, SongMixUnavailableError


def _facade(*, names: list[str], indexed: set[str], cold: int = 5) -> tuple[SongMixFacade, MagicMock]:
    db = MagicMock()
    db.ml.list_vector_collection_names.return_value = names
    db.ml.has_vector_index.side_effect = lambda b: b in indexed
    db.ml.embedding_counts.return_value.cold_count = cold
    config = MagicMock()
    config.get.side_effect = lambda key, default=None: "musicnn" if key == "pp_backbone_id" else default
    return SongMixFacade(db=db, config_service=config), db


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves("A request they cannot honour is refused with the reason")
@pytest.mark.unit
def test_an_unknown_backbone_and_a_backbone_without_an_index_are_refused() -> None:
    facade, _ = _facade(names=["effnet", "musicnn"], indexed={"effnet"})
    with pytest.raises(ValueError, match="Unknown backbone"):
        facade.path(MagicMock(), MagicMock(), 10, "nope")
    with pytest.raises(SongMixUnavailableError):
        facade.alchemy([(MagicMock(), 1.0)], [], 10, "musicnn")  # default backbone has no index


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves("A request they cannot honour is refused with the reason")
@pytest.mark.unit
def test_a_descriptor_that_resolves_to_no_song_is_refused() -> None:
    facade, _ = _facade(names=["effnet"], indexed={"effnet"})
    with (
        patch("nomarr.facades.song_mix.resolve_seed_descriptor_to_file", return_value=(None, "none")),
        pytest.raises(ValueError, match="could not be resolved"),
    ):
        facade.path_for_descriptors({"title": "a", "artist": "b"}, {"title": "c", "artist": "d"})


@pytest.mark.spec("20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes")
@pytest.mark.proves(
    "Nomarr leaves them out of personal playlists, mixes, similar songs, song paths and text search, and plays of them do not count toward a listener's taste."
)
@pytest.mark.unit
def test_song_path_and_alchemy_are_given_the_talk_songs() -> None:
    talk = frozenset({MagicMock()})
    facade, _ = _facade(names=["effnet", "musicnn"], indexed={"musicnn"})
    facade._talk_songs = lambda: talk  # type: ignore[assignment]
    with (
        patch("nomarr.facades.song_mix.find_song_path", return_value=[]) as path,
        patch("nomarr.facades.song_mix.find_song_alchemy", return_value=[]) as alchemy,
    ):
        facade.path(MagicMock(), MagicMock(), 10)
        facade.alchemy([(MagicMock(), 1.0)], [], 10)
    assert path.call_args.args[-1] is talk
    assert alchemy.call_args.args[-1] is talk
