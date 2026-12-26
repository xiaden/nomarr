"""A marked song whose file changed holds a new recording: it is measured afresh."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from nomarr.components.library import replaced_files_comp as replaced
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_PATH = "Abba/Gold/a.flac"
_SHORT = "flac 16-bit 22.05kHz"


def _run(monkeypatch: pytest.MonkeyPatch, record: tuple[str | None, str | None] | None, fingerprint: str) -> MagicMock:
    db = MagicMock()
    db.library.get_conversion.return_value = record
    monkeypatch.setattr(replaced, "set_chromaprint", MagicMock())
    monkeypatch.setattr(
        replaced, "fingerprint_new_files", lambda entries, _library: {e["path"]: fingerprint for e in entries}
    )
    monkeypatch.setattr(
        replaced, "song_identity_for", lambda _library, path: SongIdentity(LibraryIdentity("lib"), path)
    )
    entry = {"path": f"/music/{_PATH}", "normalized_path": _PATH, "file_size": 1, "modified_time": 2}
    known = {entry["path"]: SimpleNamespace(candidate=SimpleNamespace(song=SimpleNamespace(chromaprint="old")))}
    replaced.reimport_replaced_songs(db, MagicMock(), [entry], known)  # type: ignore[arg-type]
    return db


@pytest.mark.spec("20261226-060352-a-new-recording-in-the-file-of-a-song-with-no-better-copy-is-measured-af")
@pytest.mark.proves(
    "A scan compares the fingerprint of the changed file of a marked song as it does for a song on the list."
)
@pytest.mark.parametrize(
    ("record", "reimported"),
    [
        ((_SHORT + "; no better copy", None), True),  # left out of the list, but a new recording is measured afresh
        ((_SHORT, "sample rate under 38 kHz"), True),
        ((_SHORT + "; no better copy; dismissed", None), False),  # dismissed: the owner's word stays
        ((_SHORT, None), False),  # neither flagged nor marked
    ],
)
def test_a_marked_song_is_measured_afresh_when_its_file_holds_a_new_recording(
    monkeypatch: pytest.MonkeyPatch, record: tuple[str, str | None], reimported: bool
) -> None:
    db = _run(monkeypatch, record, "new")

    assert db.library.replace_song_for_reimport.called is reimported
