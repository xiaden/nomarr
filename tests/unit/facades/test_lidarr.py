"""The Lidarr facade: off by default, its status and test never expose the key, and sends albums by their songs' tokens."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr  # noqa: F401  (fixture)

from nomarr.facades.lidarr import LidarrFacade
from nomarr.helpers.config_schema import DynamicConfig
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted, LidarrRequestRecord
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator
from nomarr.services.config_svc import ConfigService
from nomarr.services.lidarr_svc import LidarrService

LIB = "11111111-1111-4111-8111-111111111111"


def _facade(url: str = "", *, enabled: bool = False, key: str = "", queued: int = 0) -> tuple[LidarrFacade, Any]:
    settings = {"lidarr_enabled": enabled, "lidarr_url": url, "lidarr_api_key": key, "lidarr_path_map": ""}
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
            line_up_flagged=MagicMock(return_value=LidarrAccepted(albums=4, songs=30)),
            line_up_albums=MagicMock(return_value=LidarrAccepted(albums=1, songs=3)),
        ),
        library=SimpleNamespace(
            get_library_by_uuid=lambda uuid: SimpleNamespace(root_path="/music", name="Main") if uuid == LIB else None,
        ),
    )
    config: Any = SimpleNamespace(get=lambda k, default=None: settings.get(k, default))
    service = LidarrService(db, config)
    return LidarrFacade(db, service), db


def _token(library: str = LIB, path: str = "Abba/x.opus") -> str:
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

    return encode_song_locator(SongIdentity(LibraryIdentity(library), path))


@pytest.mark.spec("20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves("Lidarr is an optional connection that is off until the user turns it on")
@pytest.mark.unit
def test_the_connection_is_off_by_default_with_no_address_and_no_key() -> None:
    defaults = DynamicConfig()

    assert defaults.lidarr_enabled is False
    assert not defaults.lidarr_url
    assert not defaults.lidarr_api_key


@pytest.mark.spec("20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves("Lidarr is an optional connection that is off until the user turns it on")
@pytest.mark.unit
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


@pytest.mark.spec("20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on")
@pytest.mark.proves("With the connection off Nomarr opens no connection to Lidarr, queues nothing for it")
@pytest.mark.unit
def test_sending_albums_is_refused_while_the_connection_is_off_or_incomplete() -> None:
    for facade, db in (_facade(), _facade("http://lidarr:8686", enabled=True, key="")):
        with pytest.raises(ValueError, match="off or incomplete"):
            facade.reacquire([_token()])
        with pytest.raises(ValueError, match="off or incomplete"):
            facade.reacquire_all("mp3 under 224k")
        db.lidarr.line_up_flagged.assert_not_called()
        db.lidarr.line_up_albums.assert_not_called()


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("an album is sent to Lidarr to fetch a better copy, one album or a whole list at a time")
@pytest.mark.unit
def test_an_album_is_named_by_a_song_token_once_and_a_bad_token_or_too_many_albums_are_refused() -> None:
    facade, db = _facade("http://lidarr:8686", enabled=True, key=API_KEY)

    assert facade.reacquire([_token(), _token(), _token(path="Abba/Gold/y.opus")]) == LidarrAccepted(1, 3)
    assert db.lidarr.line_up_albums.call_args.args[0] == [(LIB, "Abba/x.opus"), (LIB, "Abba/Gold/y.opus")]
    with pytest.raises(ValueError, match="not"):
        facade.reacquire(["nom1-not-a-token"])
    with pytest.raises(ValueError, match="Unknown library"):
        facade.reacquire([_token(library="22222222-2222-4222-8222-222222222222")])
    with pytest.raises(ValueError, match="At most"):
        facade.reacquire([_token(path=f"A/{n}.opus") for n in range(501)])


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("Every count of what was sent is in albums, as Lidarr downloads them.")
@pytest.mark.unit
def test_the_line_shows_what_waits_what_is_worked_on_and_the_latest_outcomes_by_song_token() -> None:
    facade, _ = _facade("http://lidarr:8686", enabled=True, key=API_KEY)

    line = facade.line()

    assert (line.waiting_songs, line.waiting_albums, line.current) == (31, 5, "Abba/Gold")
    assert line.counts == {"next": 1, "in_line": 4, "searching": 1, "grabbed": 2}  # albums
    ((token, record),) = line.recent
    assert decode_song_locator(token).path == "Abba/x.opus"
    assert (record.outcome, record.detail) == ("grabbed", "Abba - Arrival [FLAC]")


@pytest.mark.spec("20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi")
@pytest.mark.proves("stored only encrypted, under a key kept outside the database")
@pytest.mark.unit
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
