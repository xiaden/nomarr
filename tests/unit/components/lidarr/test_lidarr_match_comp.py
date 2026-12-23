"""A Nomarr song is matched to Lidarr's track file by path, through the path map or Lidarr's root folders.

Nomarr stores no MusicBrainz ids yet, so the path decides which Lidarr track a song is.
"""

from __future__ import annotations

import unicodedata

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr  # noqa: F401  (fixture)

from nomarr.components.lidarr.lidarr_client_comp import LidarrClient
from nomarr.components.lidarr.lidarr_match_comp import LidarrCatalog
from nomarr.components.lidarr.lidarr_paths_comp import lidarr_paths_for, parse_path_map


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
def test_a_path_map_reads_pairs_longest_lidarr_prefix_first() -> None:
    assert parse_path_map(" /data/media/music/Music:/music/, /data:/mnt ") == (
        ("/data/media/music/Music", "/music"),
        ("/data", "/mnt"),
    )
    assert parse_path_map("") == ()
    assert parse_path_map(None) == ()


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
@pytest.mark.parametrize("text", ["/data", "data:/music", "/data:music", ":", "/a:/b,/c"])
def test_a_path_map_entry_that_is_not_a_pair_of_absolute_paths_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="must look like"):
        parse_path_map(text)


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
def test_the_map_decides_when_it_covers_the_path_and_roots_are_used_when_there_is_no_map() -> None:
    mapped = (("/data/media/music/Music", "/music"),)
    assert lidarr_paths_for("/music/A/x.opus", "/music", mapped, ["/other"]) == ["/data/media/music/Music/A/x.opus"]
    assert lidarr_paths_for("/elsewhere/x.opus", "/music", mapped, ["/other"]) == []
    # A map that covers other folders does not hide a library it does not mention.
    assert lidarr_paths_for("/vault/A/x.opus", "/vault", mapped, ["/r1"]) == ["/r1/A/x.opus"]
    assert lidarr_paths_for("/music/A/x.opus", "/music", (), ["/r1/", "/r2"]) == ["/r1/A/x.opus", "/r2/A/x.opus"]
    # A path outside the library root is nowhere in Lidarr; a prefix that merely shares letters is not inside it.
    assert lidarr_paths_for("/musical/A/x.opus", "/music", (), ["/r1"]) == []


def _library(fake: FakeLidarr) -> None:
    fake.add_artist(1, "Abba", "Abba")
    fake.add_artist(2, "\u2217NSYNC", "\u2217NSYNC")
    fake.add_track_file(1, 11, "/data/media/music/Music/Abba/Arrival (1976)/01 - Dancing Queen.opus")
    fake.add_track_file(
        2, 22, unicodedata.normalize("NFD", "/data/media/music/Music/\u2217NSYNC/No Strings/01 - Bye.opus")
    )


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
def test_a_song_is_found_by_its_library_relative_path_under_lidarrs_root_folder(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    catalog = LidarrCatalog(LidarrClient(fake_lidarr.url, API_KEY), ())

    found = catalog.find_track("/music/Abba/Arrival (1976)/01 - Dancing Queen.opus", "/music")

    assert found is not None
    assert (found.artist_id, found.artist_name, found.album_id) == (1, "Abba", 11)


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
def test_a_song_is_found_through_the_path_map_and_names_match_whatever_their_unicode_form(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _library(fake_lidarr)
    catalog = LidarrCatalog(LidarrClient(fake_lidarr.url, API_KEY), parse_path_map("/data/media/music/Music:/mnt/lib"))

    found = catalog.find_track("/mnt/lib/\u2217NSYNC/No Strings/01 - Bye.opus", "/mnt/lib")

    assert found is not None
    assert found.album_id == 22


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
@pytest.mark.parametrize(
    "path",
    [
        "/music/Abba/Arrival (1976)/01 - Dancing Queen.mp3",  # the file Lidarr knows has another extension
        "/music/Unknown Artist/x.opus",  # no such artist in Lidarr
        "/music/Abba/Arrival (1976)/missing.opus",  # artist known, no track file at that path
        "/elsewhere/Abba/Arrival (1976)/01 - Dancing Queen.opus",  # outside the library root
    ],
)
def test_a_song_lidarr_has_no_track_file_for_is_not_found(fake_lidarr: FakeLidarr, path: str) -> None:  # noqa: F811
    _library(fake_lidarr)
    catalog = LidarrCatalog(LidarrClient(fake_lidarr.url, API_KEY), ())

    assert catalog.find_track(path, "/music") is None


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.unit
def test_artist_files_are_read_once_per_artist_for_a_whole_batch(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    fake_lidarr.add_track_file(1, 12, "/data/media/music/Music/Abba/Arrival (1976)/02 - Money.opus")
    catalog = LidarrCatalog(LidarrClient(fake_lidarr.url, API_KEY), ())

    catalog.find_track("/music/Abba/Arrival (1976)/01 - Dancing Queen.opus", "/music")
    catalog.find_track("/music/Abba/Arrival (1976)/02 - Money.opus", "/music")

    asked = [c[1] for c in fake_lidarr.calls]
    assert asked.count("/api/v1/trackfile") == 1
    assert asked.count("/api/v1/artist") == 1
