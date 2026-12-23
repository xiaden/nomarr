"""Re-acquire grabs only a lossless release, as Lidarr's own "download anyway" would, and leaves profiles alone.

Everything is rejected except a release whose only objection is "profile does not allow upgrades".
"""

from __future__ import annotations

import pytest
from fake_lidarr import release

from nomarr.components.lidarr.lidarr_release_comp import pick_release

UPGRADES = "Existing files and the Quality profile does not allow upgrades"


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_the_closest_titled_lossless_release_is_picked() -> None:
    releases = [
        release("Abba - Arrival (1976) [MP3 320]", "MP3-320"),
        release("Abba - Greatest Hits [FLAC]", "FLAC"),
        release("Abba - Arrival [FLAC]", "FLAC", rejections=[UPGRADES]),
    ]

    pick = pick_release(releases, "Abba", "Arrival")

    assert pick is not None
    assert pick["title"] == "Abba - Arrival [FLAC]"


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_equally_titled_releases_go_to_the_smaller_one() -> None:
    releases = [release("Abba - Arrival", "FLAC", size=900), release("Abba - Arrival", "FLAC 24bit", size=400)]

    pick = pick_release(releases, "Abba", "Arrival")

    assert pick is not None
    assert pick["size"] == 400


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
@pytest.mark.parametrize(
    "bad",
    [
        release("Abba - Arrival", "MP3-320"),  # lossy
        release("Abba - Arrival", "FLAC", rejections=["Not wanted in blocklist"]),  # a rejection no grab overrides
        release("Abba - Arrival", "FLAC", rejections=[UPGRADES, "Release is blocklisted"]),  # one of several
        release("Abba - Arrival", "FLAC", discography=True),  # a whole discography
        {**release("Abba - Arrival", "FLAC"), "downloadAllowed": False},  # Lidarr will not download it
        {"title": "Abba - Arrival", "quality": None, "rejections": []},  # a malformed entry
    ],
)
def test_a_release_that_is_not_a_plain_downloadable_lossless_album_is_never_picked(bad: dict) -> None:
    assert pick_release([bad], "Abba", "Arrival") is None
    assert pick_release([], "Abba", "Arrival") is None
