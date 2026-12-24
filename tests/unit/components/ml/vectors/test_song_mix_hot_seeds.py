"""Song path and alchemy read a seed's vector from the hot tier too, and still refuse a song with none."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.workflows.song_mix import SongMixSeedError, find_song_alchemy, find_song_path

_SPEC = "20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-"
_LIBRARY = LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music")


def _song(name: str) -> SongIdentity:
    return SongIdentity(library=_LIBRARY, normalized_path=name)


class _Reached(Exception):  # noqa: N818
    """Raised by the patched step after the seed lookup, to stop the workflow there."""


def _db(*, hot_only: bool) -> MagicMock:
    db = MagicMock()

    def get(_backbone: str, _song: SongIdentity, *, include_hot: bool = False) -> object | None:
        if hot_only and not include_hot:
            return None
        return MagicMock(vector=(1.0, 0.0))

    db.ml.get_song_vector.side_effect = get
    return db


@pytest.mark.spec("20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix")
@pytest.mark.proves(
    "A song whose vector is stored but not yet moved to the search index can be used in a song path or song alchemy."
)
@pytest.mark.unit
def test_a_path_seed_with_only_a_hot_vector_is_accepted() -> None:
    with (
        patch("nomarr.workflows.song_mix.find_song_path_wf.song_keys", side_effect=_Reached),
        pytest.raises(_Reached),
    ):
        find_song_path(_song("a.flac"), _song("b.flac"), 10, "vibe", _db(hot_only=True))


@pytest.mark.spec("20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix")
@pytest.mark.proves(
    "A song whose vector is stored but not yet moved to the search index can be used in a song path or song alchemy."
)
@pytest.mark.unit
def test_an_alchemy_seed_with_only_a_hot_vector_is_accepted() -> None:
    db = _db(hot_only=True)
    try:
        find_song_alchemy([(_song("a.flac"), 1.0)], [], 10, "vibe", db)
    except SongMixSeedError:
        pytest.fail("a hot-only seed was refused")
    except Exception:  # whatever comes after the seed lookup is outside this test
        pass
    assert db.ml.get_song_vector.call_args.kwargs == {"include_hot": True}


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.proves("when either song has no stored vector for the backbone")
def test_a_seed_with_no_vector_at_all_keeps_the_analyse_it_first_error() -> None:
    db = MagicMock()
    db.ml.get_song_vector.return_value = None
    with pytest.raises(SongMixSeedError, match="analyse it first"):
        find_song_path(_song("a.flac"), _song("b.flac"), 10, "vibe", db)
