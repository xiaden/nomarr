"""The Lidarr connection's two tables on real PostgreSQL: folder notices and re-acquire requests.

Notices must survive a restart and a Lidarr outage.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord
from nomarr.helpers.time_helper import now_ms

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.fixture(autouse=True)
def _empty_lidarr_tables(db):
    # The tables are not seeded by other tests; start and leave each test with none.
    from sqlalchemy import text

    session = db.lidarr._repo._session

    def empty() -> None:
        session.execute(text("DELETE FROM lidarr_notices"))
        session.execute(text("DELETE FROM lidarr_requests"))
        session.commit()

    empty()
    yield
    empty()


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
@pytest.mark.proves("one entry per folder, bounded at 100,000")
def test_a_folder_is_queued_once_and_the_queue_is_bounded(db) -> None:
    assert db.lidarr.queue_folders(["/music/A", "/music/B", "/music/A"], max_queued=10) == 2
    assert db.lidarr.queue_folders(["/music/A", "/music/C"], max_queued=10) == 1
    assert db.lidarr.count_queued_folders() == 3
    # At the bound, further folders are not added (and nothing raises).
    assert db.lidarr.queue_folders(["/music/D", "/music/E"], max_queued=3) == 0
    assert db.lidarr.count_queued_folders() == 3


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
@pytest.mark.proves("is retried after 60 seconds doubling up to one hour")
def test_a_failed_folder_waits_longer_each_time_and_a_reported_one_leaves(db) -> None:
    db.lidarr.queue_folders(["/music/A", "/music/B"], max_queued=10)
    assert db.lidarr.due_folders(10) == ["/music/A", "/music/B"]

    db.lidarr.folders_failed(["/music/A"], "Lidarr refused the API key", retry_s=60, retry_max_s=3600)
    assert db.lidarr.due_folders(10) == ["/music/B"]  # A waits now
    assert db.lidarr.last_folder_error() == "Lidarr refused the API key"

    wait_1 = _next_try(db, "/music/A") - now_ms().value
    db.lidarr.folders_failed(["/music/A"], "again", retry_s=60, retry_max_s=3600)
    wait_2 = _next_try(db, "/music/A") - now_ms().value
    assert 55_000 < wait_1 <= 60_000
    assert 115_000 < wait_2 <= 120_000
    for _ in range(12):
        db.lidarr.folders_failed(["/music/A"], "again", retry_s=60, retry_max_s=3600)
    assert _next_try(db, "/music/A") - now_ms().value <= 3_600_000

    db.lidarr.folders_reported(["/music/A", "/music/B"], read_at=now_ms().value + 1)
    assert db.lidarr.count_queued_folders() == 0


@pytest.mark.spec("20261224-111040-a-folder-changed-again-while-lidarr-is-being-told-stays-queued")
@pytest.mark.proves("A folder that is changed again while its notice is being sent stays queued.")
def test_a_folder_changed_again_during_a_send_stays_queued(db) -> None:
    db.lidarr.queue_folders(["/music/A", "/music/B"], max_queued=10)
    read_at = now_ms().value + 1
    db.lidarr._repo._session.execute(
        text("UPDATE lidarr_notices SET queued_at = :t WHERE folder = '/music/A'"),
        {"t": read_at + 1},
    )  # A converted again after the send read the queue
    db.lidarr._repo._session.commit()
    assert db.lidarr.queue_folders(["/music/A"], max_queued=10) == 0  # already queued: not new
    db.lidarr.folders_reported(["/music/A", "/music/B"], read_at=read_at)
    assert db.lidarr.due_folders(10) == ["/music/A"]


def _next_try(db, folder: str) -> int:
    row = db.lidarr._repo._session.execute(
        text("SELECT next_try_at FROM lidarr_notices WHERE folder = :f"), {"f": folder}
    ).one()
    db.lidarr._repo._session.rollback()
    return int(row[0])


LIB = "11111111-1111-4111-8111-111111111111"


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves("already grabbed by an earlier request")
def test_a_request_is_replaced_by_its_latest_outcome_and_an_album_is_found_by_outcome(db) -> None:
    db.lidarr.save_requests([LidarrRequestRecord(LIB, "A/1.opus", None, "searching", None)])
    db.lidarr.save_requests([LidarrRequestRecord(LIB, "A/1.opus", 11, "grabbed", "A - X [FLAC]")])

    assert [(r.normalized_path, r.outcome, r.album_id) for r in db.lidarr.list_requests(("searching", "grabbed"))] == [
        ("A/1.opus", "grabbed", 11)
    ]
    assert db.lidarr.album_request(11, ("grabbed", "queued")).detail == "A - X [FLAC]"
    assert db.lidarr.album_request(11, ("queued",)) is None
    assert db.lidarr.album_request(99, ("grabbed",)) is None


def _outcomes(db) -> dict[str, str]:
    everything = (
        "next",
        "scanned",
        "in_line",
        "searching",
        "grabbed",
        "failed",
        "no_lossless",
        "artist_added",
        "matched",
    )
    return {r.normalized_path: r.outcome for r in db.lidarr.list_requests(everything)}


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.proves("a request whose song is no longer flagged is forgotten")
def test_requests_of_songs_no_longer_flagged_are_forgotten(db, seed_data) -> None:
    flagged, unflagged = seed_data["song_identities"][:2]
    db.library.set_conversion(flagged, source="mp3 128k", reacquire="mp3 under 224k")
    uuid = flagged.library.library_uuid
    db.lidarr.save_requests(
        [
            LidarrRequestRecord(uuid, flagged.normalized_path, 1, "grabbed", "x"),
            LidarrRequestRecord(uuid, unflagged.normalized_path, 2, "grabbed", "y"),
            LidarrRequestRecord(uuid, "gone/song.opus", 3, "in_line", None),
            LidarrRequestRecord(uuid, "searching/now.opus", None, "searching", None),
        ]
    )

    assert db.lidarr.prune_requests() == 2  # the unflagged song and the song that no longer exists
    assert _outcomes(db) == {flagged.normalized_path: "grabbed", "searching/now.opus": "searching"}


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves("every such song never sent, or whose last try did not work, is put in line")
def test_a_whole_reason_or_a_search_in_it_is_put_in_line_without_what_was_already_sent(db, seed_data) -> None:
    first, second, other = seed_data["song_identities"][:3]
    for song in (first, second):
        db.library.set_conversion(song, source="mp3 128k", reacquire="lowpass")
    db.library.set_conversion(other, source="mp3 96k", reacquire="mp3 under 224k")
    uuid = first.library.library_uuid

    stem = first.normalized_path.rpartition("/")[2]
    assert db.lidarr.line_up_flagged("lowpass", stem) == 1
    assert _outcomes(db) == {first.normalized_path: "in_line"}

    db.lidarr.save_requests([LidarrRequestRecord(uuid, first.normalized_path, 7, "no_lossless", "none")])
    assert db.lidarr.line_up_flagged("lowpass", "") == 2  # a try that did not work is made again
    db.lidarr.save_requests([LidarrRequestRecord(uuid, first.normalized_path, 7, "grabbed", "x")])
    assert db.lidarr.line_up_flagged("lowpass", "") == 0
    assert _outcomes(db) == {first.normalized_path: "grabbed", second.normalized_path: "in_line"}

    # The re-acquire list says the same: each song's own outcome, and how many of the reason can still be sent.
    rows = {r.song.normalized_path: r for r in db.library.list_reacquire(1000)}
    assert (rows[first.normalized_path].outcome, rows[first.normalized_path].detail) == ("grabbed", "x")
    assert (rows[other.normalized_path].outcome, rows[other.normalized_path].sendable) == (None, 1)
    assert rows[first.normalized_path].sendable == 0


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.proves(
    "It is worked off one album folder at a time: songs sent by hand first, then songs whose new artist Lidarr has scanned or whose match it has taken in, then the rest in the order sent, by path."
)
def test_the_line_gives_one_folder_at_a_time_hand_sent_first_and_survives_a_restart_and_a_stop(db) -> None:
    def put(outcome: str, *paths: str) -> None:
        db.lidarr.save_requests([LidarrRequestRecord(LIB, p, None, outcome, None) for p in paths])

    put("in_line", "A/One/1.opus", "A/One/2.opus", "A/One/CD2/1.opus", "loose.opus")
    put("scanned", "B/Two/1.opus")
    put("next", "C/Three/1.opus")
    put("grabbed", "D/Four/1.opus")
    assert db.lidarr.count_requests() == {"in_line": (4, 3), "scanned": (1, 1), "next": (1, 1), "grabbed": (1, 1)}
    assert [r.normalized_path for r in db.lidarr.recent_requests(10)] == ["D/Four/1.opus"]

    turns: list[tuple[str, str, list[str]]] = []
    while (turn := db.lidarr.next_in_line()) is not None and len(turns) < 3:
        turns.append((turn.outcome, turn.folder, db.lidarr.take_folder(turn)))
    assert turns == [
        ("next", "C/Three", ["C/Three/1.opus"]),
        ("scanned", "B/Two", ["B/Two/1.opus"]),
        ("in_line", "A/One", ["A/One/1.opus", "A/One/2.opus"]),
    ]

    assert db.lidarr.resume_interrupted_requests() == 4  # a restart: what was being worked on is next again
    assert db.lidarr.next_in_line().outcome == "next"

    put("artist_added", "E/Five/1.opus")
    put("matched", "F/Six/1.opus")
    assert db.lidarr.clear_line() == 8
    assert db.lidarr.next_in_line() is None
    assert _outcomes(db) == {"D/Four/1.opus": "grabbed"}
