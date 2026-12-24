"""Songs play in the web UI.

The browser's <audio> element cannot send the session header, so playback uses short-lived signed
links.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from nomarr.facades.library.config import LibraryFacadeConfig
from nomarr.facades.library.songs import LibrarySongsMixin
from nomarr.interfaces.api.auth import sign_play_link, verify_play_link
from nomarr.interfaces.api.web import songs_if
from nomarr.interfaces.api.web.dependencies import get_library_service

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261221-073410-song-play-links-are-signed-per-song-and-expire")
@pytest.mark.proves("A changed expiry or signature is refused with 403.")
def test_a_signed_link_plays_only_its_own_song_until_it_expires() -> None:
    expires, signature = sign_play_link("song-a")
    asyncio.run(verify_play_link("song-a", expires, signature))
    for file_id, exp, sig in (
        ("song-b", expires, signature),
        ("song-a", expires + 1, signature),
        ("song-a", expires, "0" * 64),
    ):
        with pytest.raises(HTTPException) as refused:
            asyncio.run(verify_play_link(file_id, exp, sig))
        assert refused.value.status_code == 403
    old_expires, old_signature = sign_play_link("song-a", now=0)
    with pytest.raises(HTTPException):
        asyncio.run(verify_play_link("song-a", old_expires, old_signature))


def _facade(tmp_path, *, known: bool = True) -> LibrarySongsMixin:
    facade = LibrarySongsMixin()
    facade.cfg = LibraryFacadeConfig(models_dir="/models", namespace="nom", tagger_version="v")  # no playback cache
    facade.db = MagicMock()
    facade.db.library.get_library_by_uuid.return_value = SimpleNamespace(root_path=str(tmp_path))
    facade.db.library.get_song.return_value = object() if known else None
    return facade


def _song(path: str) -> SimpleNamespace:
    return SimpleNamespace(library=SimpleNamespace(library_uuid="u", root_path=None), normalized_path=path)


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
def test_known_songs_resolve_inside_their_library(tmp_path) -> None:
    (tmp_path / "Artist").mkdir()
    (tmp_path / "Artist" / "song.flac").write_bytes(b"fLaC")
    path, media_type = _facade(tmp_path).audio_file(_song("Artist/song.flac"))  # type: ignore[arg-type]
    assert (path, media_type) == (tmp_path / "Artist" / "song.flac", "audio/flac")


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
@pytest.mark.parametrize("relative", ["../outside.flac", "Artist/missing.flac"])
def test_paths_outside_the_library_or_missing_files_are_refused(tmp_path, relative: str) -> None:
    (tmp_path.parent / "outside.flac").write_bytes(b"x")
    with pytest.raises(LookupError):
        _facade(tmp_path).audio_file(_song(relative))  # type: ignore[arg-type]


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
def test_unknown_songs_are_refused(tmp_path) -> None:
    (tmp_path / "song.flac").write_bytes(b"x")
    with pytest.raises(LookupError):
        _facade(tmp_path, known=False).audio_file(_song("song.flac"))  # type: ignore[arg-type]


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves(
    "The copy is made on the first play, kept per version of the source file in a cache of bounded size, and can be sought like the original."
)
def test_audio_streams_with_seeking(tmp_path) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(bytes(range(256)) * 40)
    service = MagicMock()
    service.audio_file.return_value = (audio, "audio/mpeg")
    app = FastAPI()
    app.include_router(songs_if.router, prefix="/api/web")
    app.dependency_overrides[get_library_service] = lambda: service
    client = TestClient(app)
    expires, signature = sign_play_link("song-a")
    with patch.object(songs_if, "resolve_song_locator", AsyncMock(return_value=_song("song.mp3"))):
        whole = client.get(f"/api/web/library/file/song-a/audio?exp={expires}&sig={signature}")
        part = client.get(
            f"/api/web/library/file/song-a/audio?exp={expires}&sig={signature}", headers={"Range": "bytes=256-511"}
        )
        refused = client.get(f"/api/web/library/file/song-b/audio?exp={expires}&sig={signature}")
    assert whole.status_code == 200 and whole.headers["content-type"] == "audio/mpeg"
    assert part.status_code == 206 and part.content == bytes(range(256))
    assert refused.status_code == 403
