"""Re-acquire against a fake Lidarr: songs are matched by path, one lossless release per album is grabbed.

The connection is optional, and Nomarr never changes Lidarr's profiles.
"""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr, release  # noqa: F401  (fixture)

from nomarr.components.lidarr.lidarr_guess_comp import same_song
from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_BLIND_HOLD_S,
    LIDARR_HOLD_S,
    LIDARR_LOOKUP_RETRY_S,
    LIDARR_MAX_DOWNLOADS,
    LIDARR_WAITING_POLL_S,
    REQUEST_ARRIVED,
    REQUEST_ARTIST_ADDED,
    REQUEST_CHANGED,
    REQUEST_DROPPED,
    REQUEST_FAILED,
    REQUEST_GRABBED,
    REQUEST_IN_LINE,
    REQUEST_MATCHED,
    REQUEST_NEXT,
    REQUEST_NO_LOSSLESS,
    REQUEST_NOT_IN_LIDARR,
    REQUEST_OTHER_EDITION,
    REQUEST_QUEUED,
    REQUEST_SCANNED,
    REQUEST_SEARCHING,
    REQUEST_TAKEN_IN,
    REQUESTS_KEPT_WHEN_SENT,
    REQUESTS_SENDABLE,
    REQUESTS_WAITING,
)
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted, LidarrRequestRecord, LidarrSong, LidarrTurn
from nomarr.services.lidarr_svc import LidarrService

LIB = "11111111-1111-4111-8111-111111111111"
UPGRADES = "Existing files and the Quality profile does not allow upgrades"


@pytest.fixture(autouse=True)
def _files_are_as_scanned(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nomarr.services.lidarr_svc.changed_on_disk", lambda _path, _song: False)


def _folder(path: str) -> str:
    return path.rpartition("/")[0]


class _Store:
    """The request table the way the database keeps it: one row per song, the latest outcome."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], LidarrRequestRecord] = {}
        self.flagged: list[str] = []  # songs on the re-acquire list, besides those named

    def save_requests(self, records: list[LidarrRequestRecord], *, keep: tuple[str, ...] = ()) -> None:
        for r in records:
            old = self.rows.get((r.library_uuid, r.normalized_path))
            if old is None or old.outcome not in keep:
                self.rows[(r.library_uuid, r.normalized_path)] = r

    def album_request(self, album_id: int, outcomes: tuple[str, ...]) -> LidarrRequestRecord | None:
        hits = [r for r in self.rows.values() if r.album_id == album_id and r.outcome in outcomes]
        return hits[-1] if hits else None

    def list_requests(self, outcomes: tuple[str, ...]) -> list[LidarrRequestRecord]:
        return [r for r in self.rows.values() if r.outcome in outcomes]

    def next_in_line(self) -> LidarrTurn | None:
        for outcome in REQUESTS_WAITING:
            for r in self.list_requests((outcome,)):
                return LidarrTurn(r.library_uuid, r.normalized_path.rpartition("/")[0], outcome)
        return None

    def take_folder(self, turn: LidarrTurn) -> list[str]:
        paths = [
            r.normalized_path
            for r in self.list_requests(REQUESTS_WAITING)
            if r.normalized_path.rpartition("/")[0] == turn.folder
        ]
        self.save_requests([LidarrRequestRecord(turn.library_uuid, p, None, REQUEST_SEARCHING, None) for p in paths])
        return paths

    def resume_interrupted_requests(self) -> int:
        stuck = [
            LidarrRequestRecord(r.library_uuid, r.normalized_path, None, REQUEST_NEXT, None)
            for r in self.list_requests((REQUEST_SEARCHING,))
        ]
        self.save_requests(stuck)
        return len(stuck)

    def line_up_albums(self, albums: list[tuple[str, str]]) -> LidarrAccepted:
        """Every flagged song in the folder of each named song goes first in line (the named one always)."""
        wanted = {(u, p) for u, named in albums for p in (named, *self.flagged) if _folder(p) == _folder(named)}
        self.save_requests(
            [LidarrRequestRecord(u, p, None, REQUEST_NEXT, None) for u, p in sorted(wanted)],
            keep=REQUESTS_KEPT_WHEN_SENT,
        )
        return LidarrAccepted(albums=len(albums), songs=len(wanted))

    def line_up(self, *paths: str) -> None:
        """What a sent list leaves behind."""
        self.save_requests([LidarrRequestRecord(LIB, p, None, REQUEST_IN_LINE, None) for p in paths])

    def outcomes(self) -> dict[str, str]:
        return {path: r.outcome for (_, path), r in self.rows.items()}

    def prune_requests(self) -> int:
        return 0


def _service(
    url: str, *, enabled: bool = True, key: str = API_KEY, path_map: str = "", add_artists: bool = False
) -> tuple[LidarrService, _Store, list[float]]:
    settings = {"lidarr_enabled": enabled, "lidarr_url": url, "lidarr_api_key": key, "lidarr_path_map": path_map}
    settings["lidarr_add_artists"] = add_artists
    store = _Store()
    db: Any = SimpleNamespace(
        lidarr=store,
        library=SimpleNamespace(
            get_library_by_uuid=lambda _uuid: SimpleNamespace(root_path="/music"),
            get_song=lambda _identity: SimpleNamespace(),
        ),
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
@pytest.mark.proves(
    "Nomarr runs Lidarr's interactive search for the song's album and posts the grab as Lidarr's own 'download anyway' does."
)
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
@pytest.mark.proves("When usable releases exist but none is that edition, nothing is grabbed.")
@pytest.mark.unit
def test_an_album_offered_only_as_a_shorter_edition_is_reported_and_not_grabbed(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.albums[12]["releases"] = [
        {"title": "Voulez-Vous", "disambiguation": "deluxe", "trackCount": 13, "duration": 3000000, "monitored": True}
    ]
    page = {"infoUrl": "https://indexer.invalid/1", "albumTitle": "Voulez-Vous"}
    fake_lidarr.releases[12] = [
        release("Abba - Voulez-Vous [FLAC]", "FLAC", **page),
        release("Abba - Voulez-Vous [MP3]", "MP3-320", size=2400 * 40_000, **page),
    ]
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song("Abba/Voulez-Vous/01.opus")])

    assert fake_lidarr.grabs() == []
    row = store.rows[(LIB, "Abba/Voulez-Vous/01.opus")]
    assert row.outcome == REQUEST_OTHER_EDITION
    assert row.detail == "1 lossless release found, but not of Voulez-Vous deluxe"


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves(
    "A release is usable when it is FLAC or ALAC, is no discography, and its only rejections are 'the profile does not allow upgrades' or 'existing files'."
)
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

    service.process([_song("Abba/Voulez-Vous/01.opus"), _song("Abba/Unknown/01.opus"), _song("Nobody/One/01.opus")])

    assert fake_lidarr.grabs() == []
    assert store.rows[(LIB, "Abba/Voulez-Vous/01.opus")].outcome == REQUEST_NO_LOSSLESS
    assert store.rows[(LIB, "Abba/Voulez-Vous/01.opus")].detail == "Lidarr ruled out the lossless release: Blocklisted"
    assert store.rows[(LIB, "Abba/Unknown/01.opus")].outcome == REQUEST_NOT_IN_LIDARR
    assert store.rows[(LIB, "Abba/Unknown/01.opus")].detail == "it has the artist, but not this file"
    assert store.rows[(LIB, "Nobody/One/01.opus")].outcome == REQUEST_NOT_IN_LIDARR
    assert store.rows[(LIB, "Nobody/One/01.opus")].detail == "add the artist there, then try again"


@pytest.mark.spec("20261224-131930-an-album-that-is-already-downloading-or-was-grabbed-before-is-not-grabbe")
@pytest.mark.proves("An album that is already downloading or was grabbed before is not grabbed again")
@pytest.mark.unit
def test_an_album_lidarr_is_already_downloading_or_an_earlier_request_grabbed_is_not_grabbed_again(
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


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("It stands still, with the reason shown, while the connection is off or unusable")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("settings", "reason"),
    [
        ({"url": "http://127.0.0.1:9"}, "could not be reached"),
        ({"key": "not-the-key-xyz"}, "refused the API key"),
        ({"enabled": False}, "off"),
        ({"key": ""}, "No Lidarr API key"),
        ({"url": "not a url"}, "must start with http"),
    ],
)
def test_the_line_waits_while_lidarr_cannot_be_asked_and_says_why_without_the_key(
    fake_lidarr: FakeLidarr,  # noqa: F811
    settings: dict[str, Any],
    reason: str,
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(**{"url": fake_lidarr.url, **settings})
    store.line_up("Abba/Arrival/01.opus")
    service.submit_albums([(LIB, "Abba/Voulez-Vous/01.opus")])

    assert service.run_next() == LIDARR_HOLD_S

    assert reason in str(service.held)
    assert "not-the-key-xyz" not in str(service.held)
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_IN_LINE, "Abba/Voulez-Vous/01.opus": REQUEST_NEXT}
    assert fake_lidarr.grabs() == []


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("songs sent by hand first")
@pytest.mark.unit
def test_the_line_is_worked_off_one_album_folder_at_a_time_and_a_song_sent_by_hand_goes_first(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus", "Abba/Arrival/02.opus")
    assert service.submit_albums([(LIB, "Abba/Voulez-Vous/01.opus")]).songs == 1
    assert service.submit_albums([]).songs == 0

    assert service.run_next() == 0
    assert store.outcomes() == {
        "Abba/Arrival/01.opus": REQUEST_IN_LINE,
        "Abba/Arrival/02.opus": REQUEST_IN_LINE,
        "Abba/Voulez-Vous/01.opus": REQUEST_GRABBED,
    }
    assert service.run_next() == 0
    assert set(store.outcomes().values()) == {REQUEST_GRABBED}
    assert service.run_next() == LIDARR_WAITING_POLL_S  # nothing left
    assert len(fake_lidarr.grabs()) == 2


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("Lidarr has too many albums in its download queue")
@pytest.mark.unit
def test_a_full_lidarr_holds_the_line_but_not_a_song_sent_by_hand_and_the_line_goes_on_by_itself(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.queue = [{"albumId": 1000 + n} for n in range(LIDARR_MAX_DOWNLOADS)]
    service, store, _ = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus")

    assert service.run_next() == LIDARR_HOLD_S
    assert f"already has {LIDARR_MAX_DOWNLOADS} albums" in str(service.held)
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_IN_LINE}

    service.submit_albums([(LIB, "Abba/Voulez-Vous/01.opus")])
    assert service.run_next() == 0
    assert store.rows[(LIB, "Abba/Voulez-Vous/01.opus")].outcome == REQUEST_GRABBED

    fake_lidarr.queue.pop()
    assert service.run_next() == 0
    assert service.held is None
    assert store.rows[(LIB, "Abba/Arrival/01.opus")].outcome == REQUEST_GRABBED


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("its indexers are paused")
@pytest.mark.unit
def test_paused_indexers_hold_the_line_instead_of_reporting_that_nothing_was_found(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.releases = {}
    fake_lidarr.health = [{"source": "IndexerStatusCheck", "type": "error", "message": "All indexers are unavailable"}]
    service, store, _ = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus")

    assert service.run_next() == LIDARR_HOLD_S
    assert "paused all its indexers" in str(service.held)
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_IN_LINE}

    fake_lidarr.health = [{"source": "IndexerStatusCheck", "type": "warning", "message": "One is unavailable"}]
    assert service.run_next() == 0
    assert store.rows[(LIB, "Abba/Arrival/01.opus")].detail == "Lidarr's search found nothing"


def _searches(fake: FakeLidarr) -> int:
    return sum(1 for c in fake.calls if c[:2] == ("GET", "/api/v1/release"))


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves(
    "when none of them is found either, the line waits, because the indexers are the problem and not the song"
)
@pytest.mark.unit
def test_searches_that_find_nothing_at_all_hold_the_line_until_one_finds_something(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    # When Deezer refuses Lidarr's login, every search comes back empty and Lidarr reports no error.
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.add_artist(2, "Various Artists", "Various Artists", files=900)  # no artist to judge a search by
    fake_lidarr.add_track_file(2, 21, "/data/media/music/Music/Various Artists/Hits/01.opus")
    fake_lidarr.add_artist(3, "Blur", "Blur", files=50)
    fake_lidarr.add_track_file(3, 31, "/data/media/music/Music/Blur/Parklife/01.opus")
    fake_lidarr.releases = {}
    service, store, pauses = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus")

    assert service.run_next() == LIDARR_BLIND_HOLD_S
    assert "not even for albums that should be there" in str(service.held)
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_IN_LINE}
    assert _searches(fake_lidarr) == 2  # the album and Blur's
    assert pauses == [15]

    fake_lidarr.releases = {31: [release("Blur - Parklife", "MP3-320")]}
    assert service.run_next() == 0
    assert service.held is None
    assert store.rows[(LIB, "Abba/Arrival/01.opus")].detail == "Lidarr's search found nothing"


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves(
    "When a search finds nothing though no pause is reported, albums that should be found are searched too"
)
@pytest.mark.unit
def test_an_empty_search_is_checked_against_the_last_album_that_was_found(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus")
    assert service.run_next() == 0
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_GRABBED}

    fake_lidarr.releases = {}  # the login expires in the middle of a list
    store.line_up("Abba/Voulez-Vous/01.opus")
    assert service.run_next() == LIDARR_BLIND_HOLD_S
    assert store.outcomes()["Abba/Voulez-Vous/01.opus"] == REQUEST_IN_LINE


@pytest.mark.spec("20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy")
@pytest.mark.proves(
    "When Lidarr has finished the download of that song and a scan has taken in the changed file, the same sound means that the new copy is the old one."
)
@pytest.mark.unit
def test_a_song_still_flagged_after_a_scan_took_in_its_new_file_is_marked(
    fake_lidarr: FakeLidarr,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[str] = []
    monkeypatch.setattr(
        "nomarr.services.lidarr_svc.mark_no_better_copy", lambda _db, song: marked.append(song.normalized_path)
    )
    monkeypatch.setattr("nomarr.services.lidarr_svc.changed_on_disk", lambda path, _song: path.name == "unscanned.opus")
    service, store, _ = _service(fake_lidarr.url)
    prints = {"A/same.opus": "AQAA", "A/unscanned.opus": "AQAB", "A/no-print.opus": None}
    service._db.library.get_song = lambda identity: (  # type: ignore[method-assign]
        SimpleNamespace(chromaprint=prints[identity.normalized_path]) if identity.normalized_path in prints else None
    )
    store.save_requests([LidarrRequestRecord(LIB, p, 11, REQUEST_ARRIVED, None) for p in (*prints, "A/gone.opus")])
    store.save_requests([LidarrRequestRecord(LIB, "B/on-its-way.opus", 12, REQUEST_GRABBED, None)])

    service.settle_arrived()

    assert marked == ["A/same.opus"]
    assert store.outcomes() == {
        "A/same.opus": REQUEST_TAKEN_IN,  # so it can be sent again when such songs are listed
        "A/unscanned.opus": REQUEST_ARRIVED,
        "A/no-print.opus": REQUEST_ARRIVED,
        "A/gone.opus": REQUEST_ARRIVED,
        "B/on-its-way.opus": REQUEST_GRABBED,
    }


SENT_AT = 1_800_000_000_000  # when the albums of the tests below were sent (ms)


@pytest.mark.spec("20261227-060411-lidarr-s-history-says-whether-a-download-has-arrived")
@pytest.mark.proves(
    "It makes no difference whether a scan has taken the new file in already, and an edited tag alone does not count."
)
@pytest.mark.parametrize("scanned_first", [True, False], ids=["scan-first", "look-first"])
@pytest.mark.parametrize("imported_as", ["01.opus", "01.flac", "01 (new name).opus", None])
@pytest.mark.unit
def test_an_import_is_an_arrival_whichever_comes_first_the_scan_or_the_look_at_lidarr(
    fake_lidarr: FakeLidarr,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    scanned_first: bool,
    imported_as: str | None,
) -> None:
    # Not imported (None): the file of a song in the album changed all the same, someone edited its tags.
    marked: list[str] = []
    monkeypatch.setattr(
        "nomarr.services.lidarr_svc.mark_no_better_copy", lambda _db, song: marked.append(song.normalized_path)
    )
    unscanned = [not scanned_first]
    monkeypatch.setattr("nomarr.services.lidarr_svc.changed_on_disk", lambda _path, _song: unscanned[0])
    service, store, _ = _service(fake_lidarr.url)
    service._db.library.get_song = lambda _identity: SimpleNamespace(chromaprint="AQAA")  # type: ignore[method-assign]
    now = [0.0]
    service._clock = lambda: now[0]
    path = "Abba/Arrival/01.opus"
    store.save_requests([LidarrRequestRecord(LIB, path, 11, REQUEST_GRABBED, "Abba - Arrival [FLAC]", SENT_AT)])
    if imported_as is not None:
        fake_lidarr.import_file(11, f"Abba/Arrival/{imported_as}", at_ms=SENT_AT + 60_000)

    service.recheck_downloads()
    unscanned[0] = False  # the scan takes the file in, at the latest now; the song sounds the same and stays flagged
    now[0] = 3600.0
    service.recheck_downloads()
    service.settle_arrived()

    renamed = imported_as == "01 (new name).opus"  # then the old file is gone, which a scan makes a gone song
    if imported_as is None or (renamed and scanned_first):
        assert (store.outcomes()[path], marked) == (REQUEST_DROPPED, [])
    else:
        assert (store.outcomes()[path], marked) == (REQUEST_TAKEN_IN, [path])


@pytest.mark.spec("20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again")
@pytest.mark.proves(
    "A grabbed song whose album has left Lidarr's queue for an hour without an import can be sent again"
)
@pytest.mark.unit
def test_an_album_gone_from_lidarrs_queue_for_an_hour_without_an_import_counts_as_dropped(
    fake_lidarr: FakeLidarr,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A Lidarr restart can lose downloads without an import or a failure.
    _lidarr_with_two_albums(fake_lidarr)
    monkeypatch.setattr("nomarr.services.lidarr_svc.changed_on_disk", lambda _path, _song: False)
    fake_lidarr.import_file(11, "Abba/Arrival/01.opus", at_ms=SENT_AT - 1)  # the copy of an earlier request
    fake_lidarr.import_file(12, "Abba/Voulez-Vous/01.opus", at_ms=SENT_AT + 1)
    service, store, _ = _service(fake_lidarr.url)
    now = [0.0]
    service._clock = lambda: now[0]
    lost, imported = "Abba/Arrival/01.opus", "Abba/Voulez-Vous/01.opus"
    store.save_requests(
        [
            LidarrRequestRecord(LIB, lost, 11, REQUEST_GRABBED, "Abba - Arrival [FLAC]", SENT_AT),
            LidarrRequestRecord(LIB, imported, 12, REQUEST_GRABBED, "Abba - Voulez-Vous [FLAC]", SENT_AT),
        ]
    )

    def look(at: float) -> str:
        now[0] = at
        service.recheck_downloads()
        return store.outcomes()[lost]

    assert look(0) == REQUEST_GRABBED
    assert store.outcomes()[imported] == REQUEST_ARRIVED  # Lidarr put its file in place
    fake_lidarr.queue = [{"albumId": 11}]  # it is there after all: the hour starts again
    assert look(3600) == REQUEST_GRABBED
    fake_lidarr.queue = []
    assert look(3700) == REQUEST_GRABBED
    fake_lidarr.status_override = 503  # Lidarr is away, so nothing is known: again from the start
    assert look(7200) == REQUEST_GRABBED
    fake_lidarr.status_override = None
    assert look(7300) == REQUEST_GRABBED
    assert look(10899) == REQUEST_GRABBED
    assert look(10900) == REQUEST_DROPPED
    assert store.outcomes()[imported] == REQUEST_ARRIVED


@pytest.mark.spec("20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again")
@pytest.mark.proves(
    "A grabbed song whose album has left Lidarr's queue for an hour without an import can be sent again"
)
@pytest.mark.unit
def test_a_dropped_album_can_be_sent_and_grabbed_again(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(fake_lidarr.url)
    store.save_requests([LidarrRequestRecord(LIB, "Abba/Arrival/01.opus", 11, REQUEST_DROPPED, None)])

    service.submit_albums([(LIB, "Abba/Arrival/01.opus")])
    service.run_next()

    assert REQUEST_DROPPED in REQUESTS_SENDABLE
    assert [g["guid"] for g in fake_lidarr.grabs()] == ["guid-Abba - Arrival [FLAC]"]
    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_GRABBED}


@pytest.mark.spec("20261225-230801-a-song-whose-file-changed-since-the-last-scan-is-not-sent-to-lidarr")
@pytest.mark.proves("A song whose file is gone or changed since the last scan is not sent.")
@pytest.mark.unit
def test_a_song_whose_file_changed_since_the_scan_is_not_sent(
    fake_lidarr: FakeLidarr,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    monkeypatch.setattr("nomarr.services.lidarr_svc.changed_on_disk", lambda path, _song: path.parent.name == "Arrival")
    service, store, _ = _service(fake_lidarr.url)
    store.line_up("Abba/Arrival/01.opus", "Abba/Voulez-Vous/01.opus")

    service.run_next()
    service.run_next()

    assert store.outcomes() == {"Abba/Arrival/01.opus": REQUEST_CHANGED, "Abba/Voulez-Vous/01.opus": REQUEST_GRABBED}
    assert len(fake_lidarr.grabs()) == 1


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("The line survives a restart")
@pytest.mark.unit
def test_the_background_thread_finishes_what_a_restart_interrupted_and_wakes_for_a_song_sent_later(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _ = _service(fake_lidarr.url)
    store.save_requests([LidarrRequestRecord(LIB, "Abba/Arrival/01.opus", None, REQUEST_SEARCHING, None)])

    def grabbed(path: str) -> bool:
        for _ in range(1000):  # 10 s
            if store.rows[(LIB, path)].outcome == REQUEST_GRABBED:
                return True
            time.sleep(0.01)
        return False

    service.start()
    try:
        assert grabbed("Abba/Arrival/01.opus")
        service.submit_albums([(LIB, "Abba/Voulez-Vous/01.opus")])  # the thread has gone to sleep for minutes
        assert grabbed("Abba/Voulez-Vous/01.opus")
    finally:
        service.stop()


@pytest.mark.spec("20261224-131930-album-searches-are-15-seconds-apart-also-across-jobs")
@pytest.mark.proves("Album searches are 15 seconds apart, also across jobs")
@pytest.mark.unit
def test_the_search_pause_holds_between_jobs_too(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, _store, pauses = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/01.opus")])
    service.process([_song("Abba/Voulez-Vous/01.opus")])

    assert pauses == [15]
    assert len(fake_lidarr.grabs()) == 2


@pytest.mark.spec("20261224-131930-an-album-that-is-already-downloading-or-was-grabbed-before-is-not-grabbe")
@pytest.mark.proves("An album that is already downloading or was grabbed before is not grabbed again")
@pytest.mark.unit
def test_sending_a_grabbed_song_again_does_not_grab_its_album_again(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _lidarr_with_two_albums(fake_lidarr)
    service, store, _pauses = _service(fake_lidarr.url)
    songs = [_song("Abba/Arrival/01.opus"), _song("Abba/Arrival/02.opus")]
    service.process(songs)

    store.flagged = ["Abba/Arrival/02.opus"]
    service.submit_albums([(LIB, "Abba/Arrival/01.opus")])  # the album again, named by one song
    assert {r.outcome for r in store.rows.values()} == {REQUEST_GRABBED}
    service.process(songs)

    assert len(fake_lidarr.grabs()) == 1


@pytest.mark.spec("20261225-230703-a-failed-lidarr-request-holds-up-no-other")
@pytest.mark.proves("A request that fails holds up no other.")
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


SHAKE = "Shake/Arms (2025)/01.opus"
SHAKE_FOLDER = "/data/media/music/Music/Shake"


def _known(name: str, foreign_id: str) -> dict[str, Any]:
    return {"artistName": name, "foreignArtistId": foreign_id, "disambiguation": ""}


@pytest.mark.spec("20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e")
@pytest.mark.proves(
    "It is added unmonitored, with no search for missing albums, so that sending one song does not make Lidarr fetch a discography."
)
@pytest.mark.unit
def test_a_missing_artist_is_added_unmonitored_and_its_song_is_searched_once_lidarr_has_scanned_the_folder(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    fake_lidarr.known_artists = [_known("Shake", "id-shake"), _known("Shaker", "id-other")]
    service, store, _ = _service(fake_lidarr.url, add_artists=True)

    service.process([_song(SHAKE), _song("Shake/Arms (2025)/02.opus")])

    assert fake_lidarr.artists_added() == [
        {
            "foreignArtistId": "id-shake",
            "artistName": "Shake",
            "path": SHAKE_FOLDER,
            "qualityProfileId": 3,  # the root folder's own defaults
            "metadataProfileId": 1,
            "tags": [],
            "monitored": False,
            "monitorNewItems": "none",
            "addOptions": {"monitor": "none", "searchForMissingAlbums": False},
        }
    ]
    assert {r.outcome for r in store.rows.values()} == {REQUEST_ARTIST_ADDED}

    for status in ("queued", "started"):  # Lidarr has not finished with the folder: nothing is searched yet
        fake_lidarr.queue_scan(SHAKE_FOLDER, status)
        service.recheck_waiting()
        assert store.rows[(LIB, SHAKE)].outcome == REQUEST_ARTIST_ADDED

    fake_lidarr.queue_scan(SHAKE_FOLDER, "completed")
    fake_lidarr.add_album(21, "Arms")
    fake_lidarr.add_track_file(100, 21, f"{SHAKE_FOLDER}/Arms (2025)/01.opus")
    fake_lidarr.releases[21] = [release("Shake - Arms [FLAC]", "FLAC", rejections=[UPGRADES])]
    service.recheck_waiting()
    assert set(store.outcomes().values()) == {REQUEST_SCANNED}  # back in line, not to be added again
    service.run_next()

    assert [g["guid"] for g in fake_lidarr.grabs()] == ["guid-Shake - Arms [FLAC]"]
    assert store.rows[(LIB, SHAKE)].outcome == REQUEST_GRABBED
    assert store.rows[(LIB, "Shake/Arms (2025)/02.opus")].outcome == REQUEST_NOT_IN_LIDARR  # scanned, not matched
    assert len(fake_lidarr.artists_added()) == 1


@pytest.mark.spec("20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e")
@pytest.mark.proves("It is added only when Lidarr's lookup gives exactly one artist of that name")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("add_artists", "known", "song", "reason"),
    [
        (False, [_known("Shake", "a")], SHAKE, "add the artist there"),
        (True, [], SHAKE, "no artist is called exactly Shake"),
        (True, [_known("Shaker", "a")], SHAKE, "no artist is called exactly Shake"),
        (True, [_known("Shake", "a"), _known("SHAKE", "b")], SHAKE, "several artists are called Shake"),
        (True, [_known("Shake", "id-abba")], SHAKE, "in another folder"),
        (True, [_known("Compilations", "a")], "Compilations/Hits/01.opus", "not named after one artist"),
        (True, [_known("Pop", "a")], "Pop/Shake/01.opus", "not named after one artist"),
        (True, [_known("Abba", "a")], "Abba/Unknown/01.opus", "it has the artist, but not this file"),
    ],
    ids=["setting-off", "unknown", "near-miss", "ambiguous", "elsewhere", "shared-folder", "genre-folder", "present"],
)
def test_no_artist_is_added_without_the_setting_and_one_exact_match(
    fake_lidarr: FakeLidarr,  # noqa: F811
    add_artists: bool,
    known: list[dict[str, Any]],
    song: str,
    reason: str,
) -> None:
    fake_lidarr.add_artist(1, "Abba", "Abba")
    fake_lidarr.artists[0]["foreignArtistId"] = "id-abba"
    fake_lidarr.add_artist(2, "Blur", "Pop/Blur")
    fake_lidarr.known_artists = known
    service, store, _ = _service(fake_lidarr.url, add_artists=add_artists)

    service.process([_song(song)])

    assert fake_lidarr.artists_added() == []
    assert store.rows[(LIB, song)].outcome == REQUEST_NOT_IN_LIDARR
    assert reason in str(store.rows[(LIB, song)].detail)


@pytest.mark.spec("20261225-230658-a-song-of-a-new-artist-waits-for-lidarr-s-scan-of-the-artist-s-folder")
@pytest.mark.proves(
    "Songs of a new artist, also of one added by hand, wait until Lidarr has scanned the artist's folder."
)
@pytest.mark.unit
def test_a_song_of_an_artist_added_by_hand_waits_for_the_same_scan(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    fake_lidarr.add_artist(1, "Shake", "Shake")
    fake_lidarr.queue_scan(SHAKE_FOLDER)
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song(SHAKE)])

    assert store.rows[(LIB, SHAKE)].outcome == REQUEST_ARTIST_ADDED


@pytest.mark.spec("20261225-230703-a-failed-lidarr-request-holds-up-no-other")
@pytest.mark.proves("A request that fails holds up no other.")
@pytest.mark.unit
def test_a_busy_artist_lookup_is_tried_again_and_one_that_stays_busy_fails_only_its_own_songs(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    fake_lidarr.known_artists = [_known("Shake", "id-shake"), _known("Muse", "id-muse")]
    fake_lidarr.lookup_failures = 4  # Shake's three tries, then Muse's first
    service, store, pauses = _service(fake_lidarr.url, add_artists=True)

    service.process([_song(SHAKE), _song("Muse/One/01.opus")])

    assert store.rows[(LIB, SHAKE)].outcome == REQUEST_FAILED
    assert store.rows[(LIB, "Muse/One/01.opus")].outcome == REQUEST_ARTIST_ADDED
    assert pauses.count(LIDARR_LOOKUP_RETRY_S) == 3


@pytest.mark.spec("20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t")
@pytest.mark.proves("The guess is confirmed when it names a song of the folder's artist that has no file yet")
@pytest.mark.unit
def test_a_file_lidarr_guessed_right_is_matched_and_its_album_downloaded_once_lidarr_took_that_in(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    folder = "Abba/Ultraviolet (2018)"
    fake_lidarr.add_album(13, "Ultraviolet")
    fake_lidarr.guess(folder, "09.opus", 13, {"id": 900, "title": "You Want More"})
    fake_lidarr.guess(folder, "10.opus", 13, {"id": 901, "title": "Touch"})  # not sent, but of the same album
    fake_lidarr.guess(folder, "11.opus", 12, {"id": 902, "title": "Other"})  # not sent, of an album nobody sent
    fake_lidarr.releases[13] = [release("Abba - Ultraviolet [FLAC]", "FLAC")]
    now = [0.0]
    service, store, _ = _service(fake_lidarr.url)
    service._clock = lambda: now[0]
    store.line_up(f"{folder}/09.opus")

    service.run_next()
    (command,) = fake_lidarr.commands()
    assert command["name"] == "ManualImport"
    assert command["replaceExistingFiles"] is False
    assert [
        (f["path"].rpartition("/")[2], f["albumId"], f["albumReleaseId"], f["trackIds"]) for f in command["files"]
    ] == [
        ("09.opus", 13, 130, [900]),
        ("10.opus", 13, 130, [901]),
    ]
    assert store.outcomes() == {f"{folder}/09.opus": REQUEST_MATCHED}
    now[0] += LIDARR_WAITING_POLL_S
    service.run_next()
    assert store.outcomes() == {f"{folder}/09.opus": REQUEST_MATCHED}  # Lidarr is still busy

    fake_lidarr.take_in()
    now[0] += LIDARR_WAITING_POLL_S
    service.run_next()
    assert store.outcomes() == {f"{folder}/09.opus": REQUEST_GRABBED}
    assert [g["guid"] for g in fake_lidarr.grabs()] == ["guid-Abba - Ultraviolet [FLAC]"]


@pytest.mark.spec("20261225-230658-a-guess-that-lidarr-did-not-keep-is-not-confirmed-again-until-the-song-i")
@pytest.mark.proves("A guess that Lidarr did not keep is not confirmed again until the song is sent again.")
@pytest.mark.unit
def test_a_match_lidarr_did_not_keep_is_not_confirmed_again_until_the_song_is_sent_again(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.guess("Abba/Arrival", "09.opus", 11, {"id": 900, "title": "Tiger"})
    service, store, _ = _service(fake_lidarr.url)
    song = _song("Abba/Arrival/09.opus")
    service.process([song])
    fake_lidarr.command_queue = []

    service.process([song])
    assert store.rows[(LIB, song.normalized_path)].outcome == REQUEST_NOT_IN_LIDARR
    assert "did not keep it" in str(store.rows[(LIB, song.normalized_path)].detail)
    assert len(fake_lidarr.commands()) == 1

    service.submit_albums([(LIB, song.normalized_path)])
    service.run_next()
    assert len(fake_lidarr.commands()) == 2


@pytest.mark.spec("20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t")
@pytest.mark.proves("a wrong song would replace the file with something else")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("track", "tags", "reason"),
    [
        (
            {"title": "Motor Species"},
            {"title": "Don't Lose Your Grip"},
            "it takes this file for Motor Species on Arrival",
        ),
        (
            {"title": "Tiger"},
            {"title": "Tiger (live)", "duration": "00:03:41.0"},
            "it takes this file for Tiger on Arrival",
        ),
        ({"title": "Tiger", "duration": 0}, {"title": "Tiger (live)"}, "it takes this file for Tiger on Arrival"),
        ({"title": "Tiger", "hasFile": True}, {}, "it already has another file for Tiger on Arrival"),
    ],
    ids=["other-song", "other-length", "length-unknown", "second-copy"],
)
def test_a_guess_that_is_another_song_or_already_has_a_file_is_not_confirmed(
    fake_lidarr: FakeLidarr,  # noqa: F811
    track: dict[str, Any],
    tags: dict[str, Any],
    reason: str,
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.guess("Abba/Arrival", "09.opus", 11, {"id": 900, **track}, **tags)
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/09.opus")])

    assert fake_lidarr.commands() == []
    row = store.rows[(LIB, "Abba/Arrival/09.opus")]
    assert row.outcome == REQUEST_NOT_IN_LIDARR
    assert str(row.detail).startswith(reason)


@pytest.mark.spec("20261225-230658-a-guess-is-not-confirmed-when-confirming-would-switch-the-edition-of-fil")
@pytest.mark.proves("A guess is not confirmed when Lidarr has files of that album from another edition")
@pytest.mark.unit
def test_a_guess_that_would_switch_the_edition_of_files_lidarr_has_is_not_confirmed(
    fake_lidarr: FakeLidarr,  # noqa: F811
) -> None:
    _lidarr_with_two_albums(fake_lidarr)
    fake_lidarr.albums[11] |= {"statistics": {"trackFileCount": 2}, "releases": [{"id": 777, "monitored": True}]}
    fake_lidarr.guess("Abba/Arrival", "09.opus", 11, {"id": 900, "title": "Tiger"})
    service, store, _ = _service(fake_lidarr.url)

    service.process([_song("Abba/Arrival/09.opus")])
    assert fake_lidarr.commands() == []
    assert "from another edition" in str(store.rows[(LIB, "Abba/Arrival/09.opus")].detail)

    fake_lidarr.albums[11]["releases"] = [{"id": 110, "monitored": True}]
    service.process([_song("Abba/Arrival/09.opus")])
    assert len(fake_lidarr.commands()) == 1


@pytest.mark.spec("20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t")
@pytest.mark.proves("with the same title (brackets, guests and text after a spaced dash left out)")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("ours", "theirs", "same"),
    [
        ("Call You Back", "Call You Back (edit)", True),
        ("Oogway Ascends (Kung Fu Panda Lofi)", "Oogway Ascends", True),
        ("Numb feat. Someone", "Numb", True),
        ("Demain, c'est loin", "Demain, c\u2019est loin", True),
        ("Missing U", "Pet a dog", False),
        ("", "", False),
    ],
)
def test_guests_and_versions_in_a_title_do_not_make_another_song(ours: str, theirs: str, same: bool) -> None:
    # The pairs are real ones, from 63 folders asked about on 2026-12-24.
    assert same_song({"title": ours, "duration": "00:03:00.0"}, {"title": theirs, "duration": 180_000}) is same
