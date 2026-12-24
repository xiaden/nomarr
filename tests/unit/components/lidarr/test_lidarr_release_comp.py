"""Re-acquire grabs only a lossless release, as Lidarr's own "download anyway" would, and leaves profiles alone.

Everything is rejected except a release whose only objection is "profile does not allow upgrades".
"""

from __future__ import annotations

import pytest
from fake_lidarr import release

from nomarr.components.lidarr.lidarr_release_comp import Edition, owned_edition, pick_release

ARRIVAL = Edition("Arrival", "Arrival", None)
UPGRADES = "Existing files and the Quality profile does not allow upgrades"


@pytest.mark.spec("20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-")
@pytest.mark.proves("Among fitting releases the one with the closest title is taken, then the smaller download")
@pytest.mark.unit
def test_the_closest_titled_lossless_release_is_picked() -> None:
    releases = [
        release("Abba - Arrival (1976) [MP3 320]", "MP3-320"),
        release("Abba - Greatest Hits [FLAC]", "FLAC"),
        release("Abba - Arrival [FLAC]", "FLAC", rejections=[UPGRADES]),
    ]

    pick = pick_release(releases, "Abba", ARRIVAL)

    assert pick is not None
    assert pick["title"] == "Abba - Arrival [FLAC]"


@pytest.mark.spec("20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-")
@pytest.mark.proves("Among fitting releases the one with the closest title is taken, then the smaller download")
@pytest.mark.unit
def test_equally_titled_releases_go_to_the_smaller_one() -> None:
    releases = [release("Abba - Arrival", "FLAC", size=900), release("Abba - Arrival", "FLAC 24bit", size=400)]

    pick = pick_release(releases, "Abba", ARRIVAL)

    assert pick is not None
    assert pick["size"] == 400


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves(
    "A release is usable when it is FLAC or ALAC, is no discography, and its only rejections are 'the profile does not allow upgrades' or 'existing files'."
)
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
    assert pick_release([bad], "Abba", ARRIVAL) is None
    assert pick_release([], "Abba", ARRIVAL) is None


def _listed(title: str, seconds: float, album: str = "Infest") -> list[dict]:
    """One release as an indexer lists it: lossless, and as MP3 at two bitrates."""
    page = {"infoUrl": f"https://indexer.invalid/{title}", "albumTitle": album}
    return [
        release(title, "FLAC", size=int(seconds * 110_000), rejections=[UPGRADES], **page),
        release(title, "MP3-320", size=int(seconds * 40_000), **page),
        release(title, "MP3-128", size=int(seconds * 16_000), **page),
    ]


def _title(releases: list[dict], edition: Edition) -> str | None:
    pick = pick_release(releases, "Papa Roach", edition)
    return pick["title"] if pick else None


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves(
    "It is the same edition when its album title contains or is contained in the album's title and its playing time, worked out from the size of its MP3 listing, is within 20 seconds of the edition's."
)
@pytest.mark.unit
def test_the_release_as_long_as_the_edition_on_disk_beats_a_closer_title() -> None:
    releases = _listed("Papa Roach - Infest", 2732) + _listed("Papa Roach - Infest (2001) [Explicit]", 3170)

    assert _title(releases, Edition("Infest", "Infest", 3175)) == "Papa Roach - Infest (2001) [Explicit]"


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves("When usable releases exist but none is that edition, nothing is grabbed.")
@pytest.mark.unit
def test_nothing_is_picked_when_every_release_runs_longer_or_shorter_than_the_edition_on_disk() -> None:
    releases = _listed("Papa Roach - Infest", 2732) + _listed("Papa Roach - Infest (Deluxe)", 3196)

    assert _title(releases, Edition("Infest", "Infest", 3175)) is None


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves("It is the same edition when its album title contains or is contained in the album's title")
@pytest.mark.unit
def test_another_album_of_the_artist_is_not_picked_for_running_as_long() -> None:
    releases = _listed("Papa Roach - Lovehatetragedy", 3175, album="Lovehatetragedy")

    assert _title(releases, Edition("Infest", "Infest", 3175)) is None


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves("Only when no release fits by playing time is one taken whose playing time is not known.")
@pytest.mark.unit
def test_the_title_decides_when_a_release_or_the_edition_has_no_known_length() -> None:
    without_mp3 = _listed("Papa Roach - Infest", 2732)[:1]
    deluxe = _listed("Papa Roach - Infest (Deluxe)", 3175)

    assert _title(without_mp3, Edition("Infest", "Infest", 3175)) == "Papa Roach - Infest"
    assert _title(without_mp3 + deluxe, Edition("Infest", "Infest", 3175)) == "Papa Roach - Infest (Deluxe)"
    assert _title(without_mp3 + deluxe, Edition("Infest", "Infest deluxe", None)) == "Papa Roach - Infest (Deluxe)"


@pytest.mark.spec("20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-")
@pytest.mark.proves(
    "The edition wanted is the one selected in Lidarr for the album. When MusicBrainz lacks its length, that of another edition with as many tracks is used"
)
@pytest.mark.unit
def test_the_edition_on_disk_is_the_one_selected_in_lidarr() -> None:
    album = {
        "title": "Infest",
        "releases": [
            {"title": "Infest", "trackCount": 11, "duration": 2732000, "monitored": False},
            {"title": "Infest", "disambiguation": "deluxe", "trackCount": 13, "duration": 3175000, "monitored": True},
        ],
    }

    assert owned_edition(album) == Edition("Infest", "Infest deluxe", 3175.0)


@pytest.mark.spec("20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-")
@pytest.mark.proves(
    "The edition wanted is the one selected in Lidarr for the album. When MusicBrainz lacks its length, that of another edition with as many tracks is used"
)
@pytest.mark.unit
def test_an_edition_without_a_length_takes_that_of_one_with_as_many_tracks() -> None:
    album = {
        "title": "Infest",
        "releases": [
            {"title": "Infest", "trackCount": 11, "duration": 2732000, "monitored": False},
            {"title": "Infest", "trackCount": 13, "duration": 3170000, "monitored": False},
            {"title": "Infest", "trackCount": 13, "duration": 0, "monitored": True},
        ],
    }

    assert owned_edition(album).seconds == 3170.0
    assert owned_edition({"title": "Infest"}) == Edition("Infest", "Infest", None)
