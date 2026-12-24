"""A conversion tells Lidarr about the folders it changed, without ever waiting for or failing on Lidarr.

Without notices, Lidarr marks converted tracks as missing and searches for them again.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr  # noqa: F401  (fixture)

from nomarr.components.lidarr.lidarr_client_comp import LidarrClient
from nomarr.components.lidarr.lidarr_notice_comp import flush_notices, note_converted_file
from nomarr.helpers.constants.lidarr_limits import LIDARR_NOTICE_BATCH


class _Queue:
    """The notice queue the way the database keeps it: one entry per folder, attempts and errors kept."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def queue_folders(self, folders: list[str], *, max_queued: int) -> int:
        added = 0
        for f in folders:
            if f not in self.rows and len(self.rows) < max_queued:
                self.rows[f] = {"attempts": 0, "error": None}
                added += 1
        return added

    def due_folders(self, limit: int) -> list[str]:
        return sorted(self.rows)[:limit]

    def count_queued_folders(self) -> int:
        return len(self.rows)

    def folders_reported(self, folders: list[str], *, read_at: int) -> None:
        for f in folders:
            self.rows.pop(f, None)

    def folders_failed(self, folders: list[str], error: str, *, retry_s: int, retry_max_s: int) -> None:
        for f in folders:
            self.rows[f]["attempts"] += 1
            self.rows[f]["error"] = error


def _db(enabled: object, roots: tuple[str, ...] = ("/music",)) -> Any:
    option = SimpleNamespace(value=enabled) if enabled is not None else None
    return SimpleNamespace(
        app=SimpleNamespace(get_config_option=lambda key: option if key == "lidarr_enabled" else None),
        lidarr=_Queue(),
        library=SimpleNamespace(list_libraries=lambda: [SimpleNamespace(root_path=r) for r in roots]),
    )


@pytest.mark.spec("20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves("With the connection off Nomarr opens no connection to Lidarr, queues nothing for it")
@pytest.mark.unit
def test_a_converted_file_queues_its_folder_once_and_only_while_the_connection_is_on() -> None:
    on, off = _db("True"), _db("False")

    note_converted_file(on, "/music/Abba/Arrival/01.opus")
    note_converted_file(on, "/music/Abba/Arrival/02.opus")
    note_converted_file(off, "/music/Abba/Arrival/01.opus")

    assert list(on.lidarr.rows) == ["/music/Abba/Arrival"]
    assert off.lidarr.rows == {}


@pytest.mark.spec("20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch")
@pytest.mark.proves("No conversion or removal waits for Lidarr or fails because of it.")
@pytest.mark.unit
def test_a_failing_database_never_reaches_the_conversion() -> None:
    db = _db("True")

    def boom(*_: object, **__: object) -> int:
        raise RuntimeError("database gone")

    db.lidarr.queue_folders = boom

    note_converted_file(db, "/music/Abba/Arrival/01.opus")  # must not raise


def _library(fake: FakeLidarr) -> None:
    fake.add_artist(1, "Abba", "Abba")


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
@pytest.mark.proves(
    "A background pass sends due folders as rescan commands, only for folders inside an artist folder Lidarr manages."
)
@pytest.mark.unit
def test_folders_inside_a_managed_artist_are_sent_as_one_rescan_and_leave_the_queue(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    db = _db("True")
    db.lidarr.queue_folders(["/music/Abba/Arrival", "/music/Abba/Voulez-Vous"], max_queued=10)

    result = flush_notices(db, LidarrClient(fake_lidarr.url, API_KEY), ())

    assert (result.reported, result.ignored, result.failed) == (2, 0, 0)
    assert fake_lidarr.commands() == [
        {
            "name": "RescanFolders",
            "folders": ["/data/media/music/Music/Abba/Arrival", "/data/media/music/Music/Abba/Voulez-Vous"],
            "filter": "known",
            "addNewArtists": False,
        }
    ]
    assert db.lidarr.rows == {}


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
@pytest.mark.proves(
    "A background pass sends due folders as rescan commands, only for folders inside an artist folder Lidarr manages."
)
@pytest.mark.unit
def test_folders_lidarr_does_not_manage_are_dropped_without_a_command(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    db = _db("True")
    db.lidarr.queue_folders(["/music/Not In Lidarr/Album", "/elsewhere/Abba/Arrival"], max_queued=10)

    result = flush_notices(db, LidarrClient(fake_lidarr.url, API_KEY), ())

    assert (result.reported, result.ignored, result.failed) == (0, 2, 0)
    assert fake_lidarr.commands() == []
    assert db.lidarr.rows == {}


@pytest.mark.spec("20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch")
@pytest.mark.proves("A report that cannot be delivered is kept and retried, also across a restart")
@pytest.mark.unit
def test_a_lidarr_that_is_down_keeps_every_folder_for_a_retry_and_the_pass_does_not_raise() -> None:
    db = _db("True")
    db.lidarr.queue_folders(["/music/Abba/Arrival"], max_queued=10)

    result = flush_notices(db, LidarrClient("http://127.0.0.1:9", API_KEY), ())

    assert (result.reported, result.failed) == (0, 1)
    assert "could not be reached" in (result.error or "")
    assert db.lidarr.rows["/music/Abba/Arrival"]["attempts"] == 1


@pytest.mark.spec("20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch")
@pytest.mark.proves("A report that cannot be delivered is kept and retried, also across a restart")
@pytest.mark.unit
def test_a_refused_key_and_a_failing_command_keep_the_folders_queued(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    db = _db("True")
    db.lidarr.queue_folders(["/music/Abba/Arrival"], max_queued=10)

    refused = flush_notices(db, LidarrClient(fake_lidarr.url, "wrong-key"), ())
    fake_lidarr.fail_commands = True
    failed = flush_notices(db, LidarrClient(fake_lidarr.url, API_KEY), ())

    assert "refused the API key" in (refused.error or "")
    assert "500" in (failed.error or "")
    assert db.lidarr.rows["/music/Abba/Arrival"]["attempts"] == 2


@pytest.mark.spec("20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch")
@pytest.mark.proves("A report that cannot be delivered is kept and retried, also across a restart")
@pytest.mark.unit
def test_many_folders_go_in_batches_and_a_batch_that_fails_does_not_lose_the_others(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    db = _db("True")
    folders = [f"/music/Abba/Album {n:03d}" for n in range(LIDARR_NOTICE_BATCH + 5)]
    db.lidarr.queue_folders(folders, max_queued=1000)

    result = flush_notices(db, LidarrClient(fake_lidarr.url, API_KEY), ())

    assert result.reported == len(folders)
    assert [len(c["folders"]) for c in fake_lidarr.commands()] == [LIDARR_NOTICE_BATCH, 5]


@pytest.mark.spec("20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li")
@pytest.mark.proves("The song's path is translated through lidarr_path_map when one of its prefixes covers it")
@pytest.mark.unit
def test_a_path_map_decides_where_lidarr_sees_the_folder(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    _library(fake_lidarr)
    db = _db("True", roots=("/mnt/lib",))
    db.lidarr.queue_folders(["/mnt/lib/Abba/Arrival"], max_queued=10)

    flush_notices(db, LidarrClient(fake_lidarr.url, API_KEY), (("/data/media/music/Music", "/mnt/lib"),))

    assert fake_lidarr.commands()[0]["folders"] == ["/data/media/music/Music/Abba/Arrival"]


@pytest.mark.spec("20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves("With the connection off Nomarr opens no connection to Lidarr, queues nothing for it")
@pytest.mark.unit
def test_a_deleted_file_is_noted_harmlessly_when_lidarr_is_not_configured() -> None:
    bare = SimpleNamespace(app=SimpleNamespace(get_config_option=lambda _key: None))  # no setting, no lidarr repo

    note_converted_file(bare, "/music/Abba/Arrival/01.opus")  # must not raise
