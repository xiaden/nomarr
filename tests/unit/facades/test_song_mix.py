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


@pytest.mark.spec("20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-")
@pytest.mark.unit
@pytest.mark.proves("when the backbone is unknown or has no vector index")
def test_an_unknown_backbone_and_a_backbone_without_an_index_are_refused() -> None:
    facade, _ = _facade(names=["effnet", "musicnn"], indexed={"effnet"})
    with pytest.raises(ValueError, match="Unknown backbone"):
        facade.path(MagicMock(), MagicMock(), 10, "nope")
    with pytest.raises(SongMixUnavailableError):
        facade.alchemy([(MagicMock(), 1.0)], [], 10, "musicnn")  # default backbone has no index


@pytest.mark.spec("20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r")
@pytest.mark.unit
@pytest.mark.proves("GET /api/web/song-mix/backbones lists the backbones that have a searchable index and the default.")
def test_the_backbone_list_holds_only_indexed_backbones_with_vectors_and_names_the_default() -> None:
    facade, db = _facade(names=["effnet", "musicnn"], indexed={"effnet"})
    assert [(b.backbone_id, b.songs) for b in facade.backbones()] == [("effnet", 5)]
    assert facade.default_backbone() == "musicnn"
    db.ml.embedding_counts.return_value.cold_count = 0
    assert facade.backbones() == []


@pytest.mark.spec("20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port")
@pytest.mark.unit
@pytest.mark.proves("A descriptor that resolves to no analysed song answers 404.")
def test_a_descriptor_that_resolves_to_no_song_is_refused() -> None:
    facade, _ = _facade(names=["effnet"], indexed={"effnet"})
    with (
        patch("nomarr.facades.song_mix.resolve_seed_descriptor_to_file", return_value=(None, "none")),
        pytest.raises(ValueError, match="could not be resolved"),
    ):
        facade.path_for_descriptors({"title": "a", "artist": "b"}, {"title": "c", "artist": "d"})
