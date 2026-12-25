"""The sound neighbour service treats an old-format cache file as a rebuild, not an error."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_sound_neighbour_comp import (
    build_sound_neighbour_index,
    save_sound_neighbour_index,
    sound_neighbour_file,
)
from nomarr.helpers.constants.user_errors import INDEX_BUILD_FAILED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.services.sound_neighbour_svc import SoundNeighbourService

if TYPE_CHECKING:
    from pathlib import Path

_LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")


def _write_index(cache_dir: Path, *, format_version: int | None = None) -> Path:
    songs = tuple(SongIdentity(library=_LIB, normalized_path=f"{i}.flac") for i in range(3))
    index = build_sound_neighbour_index(songs, np.eye(3, dtype=np.float32), "effnet", ColdVectorSignature(3, 1))
    path = sound_neighbour_file(cache_dir, "effnet")
    save_sound_neighbour_index(path, index)
    if format_version is not None:
        with np.load(path, allow_pickle=False) as data:
            arrays = {name: data[name] for name in data.files}
        meta = json.loads(str(arrays["meta"]))
        meta["format"] = format_version
        arrays["meta"] = np.array(json.dumps(meta))
        np.savez(path, **arrays)
    return path


def _service(cache_dir: Path) -> SoundNeighbourService:
    return SoundNeighbourService(MagicMock(), MagicMock(), cache_dir, lambda: "effnet")


# Spec: an index file from an older format logs one INFO line with no traceback, and the
# service answers "no index" so it gets rebuilt.
@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.proves("An index in an older format is rebuilt without being logged as a fault.")
@pytest.mark.unit
def test_old_format_file_logs_one_line_without_traceback(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    _write_index(tmp_path, format_version=1)

    with caplog.at_level(logging.DEBUG, logger="nomarr.services.sound_neighbour_svc"):
        assert _service(tmp_path).get() is None

    records = [r for r in caplog.records if r.name == "nomarr.services.sound_neighbour_svc"]
    assert [r.levelno for r in records] == [logging.INFO]
    assert records[0].exc_info is None
    assert "another version" in records[0].getMessage()


# Spec: a damaged file is still a real problem: WARNING with the traceback.
@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("No failure is silent.")
@pytest.mark.unit
def test_damaged_file_still_warns_with_traceback(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    sound_neighbour_file(tmp_path, "effnet").write_bytes(b"not an npz")

    with caplog.at_level(logging.DEBUG, logger="nomarr.services.sound_neighbour_svc"):
        assert _service(tmp_path).get() is None

    records = [r for r in caplog.records if r.name == "nomarr.services.sound_neighbour_svc"]
    assert [r.levelno for r in records] == [logging.WARNING]
    assert records[0].exc_info is not None


# Spec: a damaged index (empty or truncated file) is rebuilt, not raised out of get().
@pytest.mark.spec("20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu")
@pytest.mark.proves(
    "Nomarr builds that cache itself when it is missing, outdated or out of date with the data it was built from"
)
@pytest.mark.unit
@pytest.mark.parametrize("keep_bytes", [0, 40])
def test_empty_or_truncated_file_is_a_damaged_index_to_rebuild(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, keep_bytes: int
) -> None:
    path = _write_index(tmp_path)
    path.write_bytes(path.read_bytes()[:keep_bytes])

    with caplog.at_level(logging.WARNING, logger="nomarr.services.sound_neighbour_svc"):
        assert _service(tmp_path).get() is None

    assert any(r.levelno == logging.WARNING and r.exc_info for r in caplog.records)


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves(
    "the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings"
)
def test_a_failed_build_shows_a_fixed_sentence_in_the_status(tmp_path: Path) -> None:
    service = _service(tmp_path)
    service._db.ml.list_cold_vectors.side_effect = RuntimeError("could not read /raid/music/a.flac for row 4711")

    service._run_build()

    assert service.status()["build"]["error"] == INDEX_BUILD_FAILED
