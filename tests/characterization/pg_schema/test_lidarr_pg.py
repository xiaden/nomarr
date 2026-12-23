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
def test_a_folder_is_queued_once_and_the_queue_is_bounded(db) -> None:
    assert db.lidarr.queue_folders(["/music/A", "/music/B", "/music/A"], max_queued=10) == 2
    assert db.lidarr.queue_folders(["/music/A", "/music/C"], max_queued=10) == 1
    assert db.lidarr.count_queued_folders() == 3
    # At the bound, further folders are not added (and nothing raises).
    assert db.lidarr.queue_folders(["/music/D", "/music/E"], max_queued=3) == 0
    assert db.lidarr.count_queued_folders() == 3


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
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


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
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
def test_a_request_is_replaced_by_its_latest_outcome_and_an_album_is_found_by_outcome(db) -> None:
    db.lidarr.save_requests([LidarrRequestRecord(LIB, "A/1.opus", None, "searching", None)])
    db.lidarr.save_requests([LidarrRequestRecord(LIB, "A/1.opus", 11, "grabbed", "A - X [FLAC]")])

    assert [(r.normalized_path, r.outcome, r.album_id) for r in db.lidarr.list_requests()] == [
        ("A/1.opus", "grabbed", 11)
    ]
    assert db.lidarr.album_request(11, ("grabbed", "queued")).detail == "A - X [FLAC]"
    assert db.lidarr.album_request(11, ("queued",)) is None
    assert db.lidarr.album_request(99, ("grabbed",)) is None


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
def test_a_restart_fails_searching_requests_and_requests_of_songs_no_longer_flagged_are_forgotten(
    db, seed_data
) -> None:
    flagged, unflagged = seed_data["song_identities"][:2]
    db.library.set_conversion(flagged, source="mp3 128k", reacquire="mp3 under 224k")
    uuid = flagged.library.library_uuid
    db.lidarr.save_requests(
        [
            LidarrRequestRecord(uuid, flagged.normalized_path, 1, "grabbed", "x"),
            LidarrRequestRecord(uuid, unflagged.normalized_path, 2, "grabbed", "y"),
            LidarrRequestRecord(uuid, "gone/song.opus", 3, "failed", "z"),
            LidarrRequestRecord(uuid, "searching/now.opus", None, "searching", None),
        ]
    )

    assert db.lidarr.prune_requests() == 2  # the unflagged song and the song that no longer exists
    assert sorted(r.normalized_path for r in db.lidarr.list_requests()) == sorted(
        [flagged.normalized_path, "searching/now.opus"]
    )

    assert db.lidarr.fail_interrupted_requests("Nomarr restarted") == 1
    assert {r.normalized_path: r.outcome for r in db.lidarr.list_requests()}["searching/now.opus"] == "failed"
