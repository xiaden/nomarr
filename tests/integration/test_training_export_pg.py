"""The training export, from the route to real PostgreSQL."""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.training_export import TrainingExportFacade
from nomarr.helpers.constants.training_export import TRAINING_EXPORT_BACKBONES
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.helpers.song_locator_codec import decode_song_locator
from nomarr.interfaces.api.auth import verify_key
from nomarr.interfaces.api.v1 import export_v1_if
from nomarr.interfaces.api.web.dependencies import get_training_export_service

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.persistence.db import Database

pytestmark = pytest.mark.requires_database

_ROOT = "/srv/export-test-root"
_URL = "/v1/export/songs"


def _vector(seed: int, size: int) -> np.ndarray:
    """Values float16 holds exactly, so the export can be compared bit for bit."""
    return np.random.default_rng(seed).normal(size=size).astype(np.float16)


def _store(db: Database, song: SongIdentity, seed: int, backbones: tuple[str, ...]) -> None:
    for backbone in backbones:
        values = _vector(seed, TRAINING_EXPORT_BACKBONES[backbone])
        db.ml.replace_song_backbone_vector(
            song, backbone, BackboneVectorWrite(vector=tuple(values.tolist()), model_suite_hash="m", num_segments=1)
        )


def _tag(name: str, value: str) -> SongTagAssignment:
    return SongTagAssignment(name=name, value=value, namespace="default", confidence=1.0, source="file")


def _remove_libraries(db: Database) -> None:
    for library in db.library.list_libraries():
        db.library.remove_library(library)
    db.library.admin_cleanup_orphaned_tags()


@pytest.fixture
def songs(db: Database) -> Iterator[list[SongIdentity]]:
    """Two libraries, five songs with all three vectors and one without vibe."""
    _remove_libraries(db)
    identities: list[SongIdentity] = []
    for number, count in ((1, 4), (2, 2)):
        library = db.library.create_library(Library(name=f"Export{number}", root_path=f"{_ROOT}/{number}"))
        owner = LibraryIdentity(library_uuid=library.library_uuid or "", name=library.name, root_path=library.root_path)
        identities += db.library.add_songs_to_library_batch(
            [
                SongUpsertInput(
                    library=owner,
                    path=f"{library.root_path}/{index}.flac",
                    scan=SongScanUpdate(normalized_path=f"{index}.flac", file_size=1, modified_time=1),
                )
                for index in range(count)
            ]
        )
    for seed, song in enumerate(identities):
        incomplete = seed == 2
        _store(db, song, seed, ("musicnn", "effnet") if incomplete else tuple(TRAINING_EXPORT_BACKBONES))
    db.library.replace_song_tags(
        identities[0],
        [
            _tag("artist", "An Artist"),
            _tag("title", "A Title"),
            _tag("album", "An Album"),
            _tag("genre", "Rock"),
            _tag("genre", "Pop"),
            _tag("date", "2011-03-01"),
            _tag("original_date", "1979-05-05"),
        ],
    )
    yield identities
    _remove_libraries(db)


@pytest.fixture
def client(db: Database) -> TestClient:
    app = FastAPI()
    app.include_router(export_v1_if.router)
    app.dependency_overrides[verify_key] = lambda: None
    facade = TrainingExportFacade(db=db)
    app.dependency_overrides[get_training_export_service] = lambda: facade
    return TestClient(app)


def _read_all(client: TestClient, limit: int) -> list[dict]:
    pages: list[dict] = []
    params: dict[str, object] = {"limit": limit}
    while True:
        response = client.get(_URL, params=params)
        assert response.status_code == 200
        pages.append(response.json())
        if pages[-1]["next_cursor"] is None:
            return pages
        params["cursor"] = pages[-1]["next_cursor"]


def _position(song_id: str) -> tuple[str, str]:
    payload = decode_song_locator(song_id)
    return payload.library_uuid, payload.path


@pytest.mark.spec("20261229-071426-the-training-export-gives-every-fully-analysed-song-exactly-once")
@pytest.mark.spec("20261229-071426-the-training-export-gives-vectors-exactly-as-stored")
@pytest.mark.proves("every song that has a whole-song vector from each of the three backbones exactly once")
@pytest.mark.proves("the same values Nomarr has stored for the song")
@pytest.mark.parametrize("limit", [1, 2, 5, 1000])
def test_pages_hold_every_complete_song_once_with_its_stored_vectors(songs, client, limit: int) -> None:
    pages = _read_all(client, limit)
    exported = [song for page in pages for song in page["songs"]]
    complete = {(song.library.library_uuid, song.normalized_path): seed for seed, song in enumerate(songs) if seed != 2}

    assert all(len(page["songs"]) <= limit for page in pages)
    assert sorted(_position(song["id"]) for song in exported) == sorted(complete)
    for song in exported:
        seed = complete[_position(song["id"])]
        for backbone, size in TRAINING_EXPORT_BACKBONES.items():
            values = np.frombuffer(base64.b64decode(song["vectors"][backbone]), dtype="<f2")
            np.testing.assert_array_equal(values, _vector(seed, size))


@pytest.mark.spec("20261229-071426-the-training-export-counts-the-songs-it-leaves-out")
@pytest.mark.proves("left out of the training export and counted in the reply to its first page")
def test_a_song_missing_a_vector_is_left_out_and_counted(songs, client) -> None:
    page = client.get(_URL).json()

    assert (page["songs_total"], page["songs_left_out"], len(page["songs"])) == (5, 1, 5)


@pytest.mark.spec("20261229-071426-the-training-export-s-version-follows-what-it-holds")
@pytest.mark.proves("changes whenever a song, tag or vector it holds changes")
def test_version_follows_the_exported_data(db, songs, client) -> None:
    def version() -> str:
        return client.get(_URL, params={"limit": 1}).json()["version"]

    seen = [version()]
    assert version() == seen[0]
    db.library.replace_song_tags(songs[1], [_tag("artist", "Another Artist")])
    seen.append(version())
    _store(db, songs[0], 99, ("vibe",))
    seen.append(version())
    _store(db, songs[2], 2, ("vibe",))  # the song left out becomes complete
    seen.append(version())

    assert len(set(seen)) == len(seen)


@pytest.mark.spec("20261221-101950-storage-identifiers-never-leave-persistence")
@pytest.mark.proves("a song by its library UUID plus normalized path")
def test_the_reply_names_songs_by_library_and_path_only(songs, client) -> None:
    response = client.get(_URL)

    assert _ROOT not in response.text
    for song in response.json()["songs"]:
        assert set(song) == {"id", "artist", "title", "album", "year", "genres", "moods", "vectors"}
        assert _position(song["id"]) in {(s.library.library_uuid, s.normalized_path) for s in songs}


@pytest.mark.spec("20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type")
@pytest.mark.proves("from the release date only when there is no original one")
def test_the_export_gives_the_original_year_and_the_tags(songs, client) -> None:
    song = next(
        entry
        for entry in client.get(_URL).json()["songs"]
        if _position(entry["id"]) == (songs[0].library.library_uuid, songs[0].normalized_path)
    )

    assert (song["artist"], song["title"], song["album"], song["year"], song["genres"]) == (
        "An Artist",
        "A Title",
        "An Album",
        1979,
        ["Rock", "Pop"],
    )


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.parametrize(("params", "status"), [({"limit": 0}, 422), ({"limit": 1001}, 422), ({"cursor": "17"}, 400)])
def test_a_bad_page_request_is_refused(client, params: dict[str, object], status: int) -> None:
    assert client.get(_URL, params=params).status_code == status
