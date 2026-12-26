"""Dismissing a song and changing the bars act on the stored record at once and queue the file for its note."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.conversion import conversion_record_comp as record
from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.helpers.constants.file_states import (
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

pytestmark = [pytest.mark.unit, pytest.mark.mocked]


def _song(name: str) -> SongIdentity:
    return SongIdentity(LibraryIdentity("11111111-1111-4111-8111-111111111111"), name)


@pytest.mark.spec("20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note")
@pytest.mark.proves("The song's file is queued for a tag write, so the mark reaches the file.")
@pytest.mark.parametrize("album", [False, True])
def test_dismissing_queues_the_files_of_the_dismissed_songs_for_a_tag_write(
    monkeypatch: pytest.MonkeyPatch, album: bool
) -> None:
    moves: list[tuple[list[SongIdentity], str, str]] = []
    monkeypatch.setattr(
        record, "transition_song_state", lambda _db, songs, old, new: moves.append((list(songs), old, new))
    )
    a, b = _song("a.mp3"), _song("b.mp3")
    db = MagicMock()
    db.library.dismiss_reacquire.return_value = [a]
    db.library.dismiss_reacquire_album.return_value = [a, b]
    db.app.song_state_memberships.return_value = {a: {STATE_TAGS_CURRENT}, b: set()}

    changed = record.dismiss_album(db, a) if album else record.dismiss(db, a)

    queued = [a, b] if album else [a]
    assert changed == len(queued)
    assert moves == [(queued, STATE_WRITTEN, STATE_NOT_WRITTEN), ([a], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)]


@pytest.mark.spec("20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note")
@pytest.mark.proves("The song's file is queued for a tag write, so the mark reaches the file.")
def test_a_song_that_was_not_flagged_is_not_queued(monkeypatch: pytest.MonkeyPatch) -> None:
    moves: list[object] = []
    monkeypatch.setattr(record, "transition_song_state", lambda *args: moves.append(args))
    db = MagicMock()
    db.library.dismiss_reacquire.return_value = []

    assert record.dismiss(db, _song("a.mp3")) == 0
    assert moves == []


@pytest.mark.spec("20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once")
@pytest.mark.proves(
    "After one is changed, the list holds the songs that fall short of the new bars, without a scan, an analysis or a conversion."
)
def test_a_new_bar_gives_each_distinct_source_its_new_reason_and_a_dismissed_one_none() -> None:
    db = MagicMock()
    db.library.list_conversion_groups.return_value = [
        ("mp3 192k 44.1kHz", None),  # fine under the old bar
        ("mp3 128k 44.1kHz", "mp3 under 224k"),  # still short of it
        ("mp3 320k 44.1kHz", "mp3 under 224k"),  # no longer short of it
        ("mp3 192k 44.1kHz; dismissed", None),  # the owner said keep it
    ]
    db.library.apply_reacquire_reasons.return_value = 2

    changed = record.refresh_reacquire(db, FormatPolicy(reacquire_kbps={"mp3": 224, "other": 0}))

    assert changed == 2
    (wanted,) = db.library.apply_reacquire_reasons.call_args.args
    assert wanted == {"mp3 192k 44.1kHz": "mp3 under 224k", "mp3 320k 44.1kHz": None}


@pytest.mark.spec("20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once")
@pytest.mark.proves(
    "After one is changed, the list holds the songs that fall short of the new bars, without a scan, an analysis or a conversion."
)
def test_nothing_is_written_when_no_reason_changes() -> None:
    db = MagicMock()
    db.library.list_conversion_groups.return_value = [("mp3 128k 44.1kHz", "mp3 under 224k")]

    assert record.refresh_reacquire(db, FormatPolicy(reacquire_kbps={"mp3": 224, "other": 0})) == 0
    db.library.apply_reacquire_reasons.assert_not_called()


@pytest.mark.spec("20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record")
@pytest.mark.proves("Files that are never converted would otherwise never be checked.")
def test_the_first_assessment_stores_the_reason_the_source_has_under_the_stored_rules() -> None:
    db = MagicMock()
    db.app.get_config_option.return_value = None  # every rule at its default
    db.library.set_conversion_if_unset.return_value = True

    assert record.record_first_assessment(db, _song("a.mp3"), source="mp3 128k 44.1kHz") is True

    db.library.set_conversion_if_unset.assert_called_once_with(
        _song("a.mp3"), source="mp3 128k 44.1kHz", reacquire="mp3 under 224k"
    )
