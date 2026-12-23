"""Re-acquire against a fake Lidarr: songs are matched by path, one lossless release per album is grabbed.

The connection is optional, and Nomarr never changes Lidarr's profiles.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr, release  # noqa: F401  (fixture)

from nomarr.helpers.constants.lidarr_limits import (
    REQUEST_FAILED,
    REQUEST_GRABBED,
    REQUEST_NO_LOSSLESS,
    REQUEST_NOT_IN_LIDARR,
    REQUEST_QUEUED,
    REQUEST_SEARCHING,
)
from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord, LidarrSong
from nomarr.services.lidarr_svc import LidarrService

LIB = "11111111-1111-4111-8111-111111111111"
UPGRADES = "Existing files and the Quality profile does not allow upgrades"


class _Store:
    """The request table the way the database keeps it: one row per song, the latest outcome."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], LidarrRequestRecord] = {}

    def save_requests(self, records: list[LidarrRequestRecord], *, keep: tuple[str, ...] = ()) -> None:
        for r in records:
            old = self.rows.get((r.library_uuid, r.normalized_path))
            if old is None or old.outcome not in keep:
                self.rows[(r.library_uuid, r.normalized_path)] = r

    def album_request(self, album_id: int, outcomes: tuple[str, ...]) -> LidarrRequestRecord | None:
        hits = [r for r in self.rows.values() if r.album_id == album_id and r.outcome in outcomes]
        return hits[-1] if hits else None

    def fail_interrupted_requests(self, detail: str) -> int:
        stuck = [k for k, r in self.rows.items() if r.outcome == REQUEST_SEARCHING]
        for k in stuck:
            old = self.rows[k]
            self.rows[k] = LidarrRequestRecord(
                old.library_uuid, old.normalized_path, old.album_id, REQUEST_FAILED, detail
            )
        return len(stuck)


def _service(
    url: str, *, enabled: bool = True, key: str = API_KEY, path_map: str = ""
) -> tuple[LidarrService, _Store, list[float]]:
    settings = {"lidarr_enabled": enabled, "lidarr_url": url, "lidarr_api_key": key, "lidarr_path_map": path_map}
    store = _Store()
    db: Any = SimpleNamespace(
        lidarr=store,
        library=SimpleNamespace(get_library_by_uuid=lambda _uuid: SimpleNamespace(root_path="/music")),
    )
    pauses: list[float] = []
    config: Any = SimpleNamespace(get=lambda k, default=None: settings.get(k, default))
    # The clock stands still, so every wait is the whole pause.
    return LidarrService(db, config, pause_s=15, sleep=pauses.append, clock=lambda: 0.0), store, pauses


def _song(rel: str) -> LidarrSong:
    return LidarrSong(LIB, rel, f"/music/{rel}")


def _lidarr_with_two_albums(fake: FakeLidarr) -> None:
    fake.add_artist(1, "Abba", "Abba")
    fake.add_album(11, "Arrival")
    fake.add_album(12, "Voulez-Vous")
    fake.add_track_file(1, 11, "/data/media/music/Music/Abba/Arrival/01.opus")
    fake.add_track_file(1, 11, "/data/media/music/Music/Abba/Arrival/02.opus")
    fake.add_track_file(1, 12, "/data/media/music/Music/Abba/Voulez-Vous/01.opus")
    fake.releases[11] = [
        release("Abba - Arrival [MP3]", "MP3-320"),
        release("Abba - Arrival [FLAC]", "FLAC", rejections=[UPGRADES]),
    ]
    fake.releases[12] = [release("Abba - Voulez-Vous [FLAC]", "FLAC", rejections=[UPGRADES])]


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_songs_of_one_album_make_one_grab_and_albums_are_searched_apart(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, store, pauses = _service(fake_lidarr.url)
    songs = [_song("Abba/Arrival/01.opus"), _song("Abba/Arrival/02.opus"), _song("Abba/Voulez-Vous/01.opus")]

    service.process(songs)

    assert [g["guid"] for g in fake_lidarr.grabs()] == ["guid-Abba - Arrival [FLAC]", "guid-Abba - Voulez-Vous [FLAC]"]
    assert all(g["indexerId"] == 7 for g in fake_lidarr.grabs())
    assert {k[1]: (r.outcome, r.detail) for k, r in store.rows.items()} == {
        "Abba/Arrival/01.opus": (REQUEST_GRABBED, "Abba - Arrival [FLAC]"),
        "Abba/Arrival/02.opus": (REQUEST_GRABBED, "Abba - Arrival [FLAC]"),
        "Abba/Voulez-Vous/01.opus": (REQUEST_GRABBED, "Abba - Voulez-Vous [FLAC]"),
    }
    assert pauses == [15]  # between the two searches, not before the first
    # Profiles are never touched: the only writes are the grabs.
    assert {c[0] for c in fake_lidarr.calls} == {"GET", "POST"}
    assert {c[1] for c in fake_lidarr.calls if c[0] == "POST"} == {"/api/v1/release"}


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_a_song_lidarr_has_no_file_for_and_an_album_with_no_lossless_release_are_reported_not_grabbed(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.releases[12] = [
        release("Abba - Voulez-Vous [MP3]", "MP3-320"),
        release("Abba - Voulez-Vous [FLAC]", "FLAC", rejections=["Blocklisted"]),
    ]
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song("Abba/Voulez-Vous/01.opus"), _song("Abba/Unknown/01.opus")])

    assert fake_lidarr.grabs() == []
    assert store.rows[(LIB, "Abba/Voulez-Vous/01.opus")].outcome == REQUEST_NO_LOSSLESS
    assert store.rows[(LIB, "Abba/Unknown/01.opus")].outcome == REQUEST_NOT_IN_LIDARR


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_an_album_lidarr_is_already_downloading_or_an_earlier_request_grabbed_is_not_grabbed_again_unless_forced(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.queue = [{"albumId": 12, "title": "Voulez-Vous"}]
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/01.opus"), _song("Abba/Voulez-Vous/01.opus")])
    service.process([_song("Abba/Arrival/02.opus")])  # same album as the first song: already grabbed
    assert [g["guid"] for g in fake_lidarr.grabs()] == ["guid-Abba - Arrival [FLAC]"]
    assert store.rows[(LIB, "Abba/Voulez-Vous/01.opus")].outcome == REQUEST_QUEUED
    assert store.rows[(LIB, "Abba/Arrival/02.opus")].outcome == REQUEST_GRABBED

    service.process([_song("Abba/Arrival/02.opus")], force=True)
    assert len(fake_lidarr.grabs()) == 2


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_a_lidarr_that_is_down_or_refuses_the_key_fails_every_song_with_a_reason_that_hides_the_key(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    down, store_down, _ = _service("http://127.0.0.1:9")
    refused, store_refused, _ = _service(fake_lidarr.url, key="not-the-key-xyz")
    songs = [_song("Abba/Arrival/01.opus")]

    down.process(songs)
    refused.process(songs)

    assert "could not be reached" in (store_down.rows[(LIB, songs[0].normalized_path)].detail or "")
    refused_row = store_refused.rows[(LIB, songs[0].normalized_path)]
    assert refused_row.outcome == REQUEST_FAILED
    assert "refused the API key" in (refused_row.detail or "")
    assert "not-the-key-xyz" not in (refused_row.detail or "")


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
@pytest.mark.parametrize("settings", [{"enabled": False}, {"key": ""}, {"url": "not a url"}])
def test_an_off_or_incomplete_connection_sends_nothing(fake_lidarr: FakeLidarr, settings: dict) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(
        settings.get("url", fake_lidarr.url), enabled=settings.get("enabled", True), key=settings.get("key", API_KEY)
    )

    service.process([_song("Abba/Arrival/01.opus")])

    assert fake_lidarr.calls == []
    assert store.rows[(LIB, "Abba/Arrival/01.opus")].outcome == REQUEST_FAILED


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_submitting_shows_songs_as_searching_and_a_restart_fails_them() -> None:
    service, store, _ = _service("http://127.0.0.1:9")
    store_rows = store.rows
    service._db.lidarr = store

    assert service.submit([_song("Abba/Arrival/01.opus")]) == 1
    assert store_rows[(LIB, "Abba/Arrival/01.opus")].outcome == REQUEST_SEARCHING
    assert service.submit([]) == 0

    assert store.fail_interrupted_requests("Nomarr restarted") == 1
    assert store_rows[(LIB, "Abba/Arrival/01.opus")].outcome == REQUEST_FAILED


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_the_search_pause_holds_between_jobs_too(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, _store, pauses = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/01.opus")])
    service.process([_song("Abba/Voulez-Vous/01.opus")])

    assert pauses == [15]
    assert len(fake_lidarr.grabs()) == 2


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_sending_a_grabbed_song_again_does_not_grab_its_album_again(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _pauses = _service(fake_lidarr.url)
    songs = [_song("Abba/Arrival/01.opus"), _song("Abba/Arrival/02.opus")]
    service.process(songs)

    service.submit(songs)  # both songs again, without force
    assert {r.outcome for r in store.rows.values()} == {REQUEST_GRABBED}
    service.process(songs)

    assert len(fake_lidarr.grabs()) == 1


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
def test_an_unreadable_release_fails_its_album_and_leaves_the_others_grabbed(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    del fake_lidarr.releases[12][0]["indexerId"]
    service, store, _pauses = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/01.opus"), _song("Abba/Voulez-Vous/01.opus")])

    assert {k[1]: r.outcome for k, r in store.rows.items()} == {
        "Abba/Arrival/01.opus": REQUEST_GRABBED,
        "Abba/Voulez-Vous/01.opus": REQUEST_FAILED,
    }
