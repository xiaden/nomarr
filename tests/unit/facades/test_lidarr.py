"""The Lidarr facade: off by default, its status and test never expose the key, and sends only flagged songs.

"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr  # noqa: F401  (fixture)

from nomarr.facades.lidarr import LidarrFacade
from nomarr.helpers.config_schema import DynamicConfig
from nomarr.helpers.dto.lidarr_dto import LidarrRequestRecord
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator
from nomarr.services.config_svc import ConfigService
from nomarr.services.lidarr_svc import LidarrService

LIB = "11111111-1111-4111-8111-111111111111"


def _facade(
    url: str = "", *, enabled: bool = False, key: str = "", queued: int = 0, flagged: bool = True
) -> tuple[LidarrFacade, Any]:
    settings = {"lidarr_enabled": enabled, "lidarr_url": url, "lidarr_api_key": key, "lidarr_path_map": ""}
    song = SimpleNamespace(path="/music/Abba/x.opus", normalized_path="Abba/x.opus")
    db: Any = SimpleNamespace(
        lidarr=SimpleNamespace(
            count_queued_folders=lambda: queued,
            last_folder_error=lambda: None,
            prune_requests=lambda: 0,
            recent_requests=lambda _limit: [
                LidarrRequestRecord(LIB, "Abba/x.opus", 11, "grabbed", "Abba - Arrival [FLAC]", 5)
            ],
            list_requests=lambda _outcomes: [LidarrRequestRecord(LIB, "Abba/Gold/y.opus", None, "searching", None)],
            count_requests=lambda: {"next": (1, 1), "in_line": (30, 4), "searching": (2, 1), "grabbed": (9, 2)},
            line_up_flagged=MagicMock(return_value=30),
            save_requests=MagicMock(),
        ),
        library=SimpleNamespace(
            get_library_by_uuid=lambda uuid: SimpleNamespace(root_path="/music", name="Main", library_uuid=uuid),
            get_conversion=lambda _identity: ("mp3 128k", "mp3 under 224k" if flagged else None),
            get_song=lambda _identity: song,
        ),
    )
    config: Any = SimpleNamespace(get=lambda k, default=None: settings.get(k, default))
    service = LidarrService(db, config)
    return LidarrFacade(db, service), db


def _token() -> str:
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

    return encode_song_locator(SongIdentity(LibraryIdentity(LIB), "Abba/x.opus"))


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.proves("lidarr_enabled (false by default)")
def test_the_connection_is_off_by_default_with_no_address_and_no_key() -> None:
    defaults = DynamicConfig()

    assert defaults.lidarr_enabled is False
    assert not defaults.lidarr_url
    assert not defaults.lidarr_api_key


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.proves("says whether the connection is on and complete, how many changed folders wait")
def test_status_reports_off_on_and_incomplete_and_counts_waiting_folders_only_while_on() -> None:
    off, _ = _facade(queued=7)
    incomplete, _ = _facade("http://lidarr:8686", enabled=True, key="", queued=7)
    complete, _ = _facade("http://lidarr:8686", enabled=True, key=API_KEY, queued=7)

    assert (off.status().enabled, off.status().configured, off.status().queued_folders) == (False, False, 0)
    assert (incomplete.status().enabled, incomplete.status().configured) == (True, False)
    assert (complete.status().enabled, complete.status().configured, complete.status().queued_folders) == (
        True,
        True,
        7,
    )


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.proves(
    "answers ok or a message that names the cause (not reachable, key refused, no root folder) without the key"
)
def test_test_connection_reads_version_and_root_folders_and_says_why_it_failed(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    good, _ = _facade(fake_lidarr.url, enabled=True, key=API_KEY)
    wrong_key, _ = _facade(fake_lidarr.url, enabled=True, key="wrong-key-123")
    off, _ = _facade(fake_lidarr.url, enabled=False, key=API_KEY)
    down, _ = _facade("http://127.0.0.1:9", enabled=True, key=API_KEY)
    no_root, _ = _facade(fake_lidarr.url, enabled=True, key=API_KEY)

    ok = good.test()
    fake_lidarr.root_folders = []
    empty = no_root.test()

    assert (ok.ok, ok.version, ok.root_folders) == (True, "3.1.2.4913", ("/data/media/music/Music",))
    assert not wrong_key.test().ok
    assert "refused the API key" in wrong_key.test().message
    assert "wrong-key-123" not in wrong_key.test().message
    assert "off" in off.test().message
    assert "could not be reached" in down.test().message
    assert (empty.ok, "no root folder" in empty.message) == (False, True)


@pytest.mark.spec("20261223-055551-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves(
    "Nomarr talks to Lidarr only when the user has turned the connection on in Settings and entered Lidarr's address and API key."
)
@pytest.mark.unit
def test_sending_songs_is_refused_while_the_connection_is_off_or_incomplete() -> None:
    for facade, db in (_facade(), _facade("http://lidarr:8686", enabled=True, key="")):
        with pytest.raises(ValueError, match="off or incomplete"):
            facade.reacquire([_token()])
        with pytest.raises(ValueError, match="off or incomplete"):
            facade.reacquire_all("mp3 under 224k")
        db.lidarr.line_up_flagged.assert_not_called()


@pytest.mark.spec("20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a")
@pytest.mark.unit
@pytest.mark.proves("The song stays on the re-acquire list until its file is replaced and rescanned or it is dismissed")
def test_only_songs_still_flagged_are_sent_and_a_bad_token_or_too_many_songs_are_refused() -> None:
    facade, _ = _facade("http://lidarr:8686", enabled=True, key=API_KEY)
    dismissed, _ = _facade("http://lidarr:8686", enabled=True, key=API_KEY, flagged=False)

    with patch.object(LidarrService, "submit", return_value=1) as submit:
        assert facade.reacquire([_token(), _token()]) == 1
        assert [s.normalized_path for s in submit.call_args.args[0]] == ["Abba/x.opus"]  # twice named, once sent
    with patch.object(LidarrService, "submit", return_value=0) as submit:
        dismissed.reacquire([_token()])
        assert submit.call_args.args[0] == []
    with pytest.raises(ValueError, match="not"):
        facade.reacquire(["nom1-not-a-token"])
    with pytest.raises(ValueError, match="At most"):
        facade.reacquire([_token()] * 501)


@pytest.mark.spec("20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-")
@pytest.mark.unit
@pytest.mark.proves("shows how many songs and albums wait, the album being worked on")
def test_the_line_shows_what_waits_what_is_worked_on_and_the_latest_outcomes_by_song_token() -> None:
    facade, _ = _facade("http://lidarr:8686", enabled=True, key=API_KEY)

    line = facade.line()

    assert (line.waiting_songs, line.waiting_albums, line.current) == (31, 5, "Abba/Gold")
    assert line.counts == {"next": 1, "in_line": 30, "searching": 2, "grabbed": 9}
    ((token, record),) = line.recent
    assert decode_song_locator(token).path == "Abba/x.opus"
    assert (record.outcome, record.detail) == ("grabbed", "Abba - Arrival [FLAC]")


@pytest.mark.spec("20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi")
@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.proves("stored only encrypted, under a key kept outside the database")
def test_the_api_key_is_redacted_for_the_web_and_stored_sealed() -> None:
    service = ConfigService.__new__(ConfigService)
    import threading

    service._cache = {"lidarr_api_key": API_KEY, "lidarr_url": "http://lidarr:8686", "lidarr_enabled": True}
    service._subscriptions = {}
    service._lock = threading.Lock()
    service._write_lock = threading.Lock()
    service._logger = MagicMock()  # type: ignore[assignment]
    service._secret_key = bytes(32)

    shown = service.get_config_for_web().config
    written: dict[str, str] = {}
    with patch.object(service, "_write_to_db", lambda key, value: written.update({key: value})):
        service.set("lidarr_api_key", API_KEY)

    assert shown["lidarr_api_key"] is None
    assert shown["lidarr_url"] == "http://lidarr:8686"
    assert written["lidarr_api_key"].startswith("enc:v1:")
    assert API_KEY not in written["lidarr_api_key"]
