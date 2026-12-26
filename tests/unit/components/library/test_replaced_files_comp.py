"""A flagged song whose file changed: same sound or a new recording."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from nomarr.components.library import replaced_files_comp as replaced
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_PATH = "Abba/Gold/a.flac"
_SHORT = "flac 16-bit 22.05kHz"


def _run(
    monkeypatch: pytest.MonkeyPatch, record: tuple[str | None, str | None] | None, fingerprint: str
) -> tuple[MagicMock, MagicMock]:
    db = MagicMock()
    db.library.get_conversion.return_value = record
    marks = MagicMock()
    monkeypatch.setattr(replaced, "mark_no_better_copy", marks)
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
    return db, marks


@pytest.mark.spec("20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy")
@pytest.mark.proves(
    "When Lidarr has finished the download of that song and the file changed, the same sound means that the new copy is the old one."
)
def test_a_flagged_song_with_the_same_fingerprint_is_kept_and_offered_for_the_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, marks = _run(monkeypatch, (_SHORT, "sample rate under 38 kHz"), "old")

    marks.assert_called_once()
    db.library.replace_song_for_reimport.assert_not_called()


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
    db, marks = _run(monkeypatch, record, "new")

    assert db.library.replace_song_for_reimport.called is reimported
    marks.assert_not_called()
