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
from nomarr.helpers.constants.format_conversion import NO_BETTER_COPY_SUFFIX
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
    db.lidarr.folder_request_delivered.return_value = False
    db.app.get_config_option.return_value = None  # every rule at its default
    db.library.set_conversion_if_unset.return_value = True

    assert record.record_first_assessment(db, _song("a.mp3"), source="mp3 128k 44.1kHz") is True

    db.library.set_conversion_if_unset.assert_called_once_with(
        _song("a.mp3"), source="mp3 128k 44.1kHz", reacquire="mp3 under 224k"
    )


_SHORT = "flac 16-bit 22.05kHz"


@pytest.mark.spec("20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida")
@pytest.mark.proves(
    "Lidarr may give the new file another name, or convert it before Nomarr sees it, so neither the song's old path nor the file's format tells which copy it is."
)
@pytest.mark.parametrize("delivered", [True, False])
def test_the_first_assessment_marks_a_short_lossless_source_after_a_delivered_download(delivered: bool) -> None:
    db = MagicMock()
    db.app.get_config_option.return_value = None
    db.lidarr.folder_request_delivered.return_value = delivered

    record.record_first_assessment(db, _song("Abba/Gold/a.flac"), source=_SHORT)

    db.lidarr.folder_request_delivered.assert_called_once_with(
        _song("a").library.library_uuid, "Abba/Gold/a.flac", or_on_its_way=True
    )
    stored = _SHORT + NO_BETTER_COPY_SUFFIX if delivered else _SHORT
    # Switched on, the marked song is off the list; unmarked it is flagged for its sample rate.
    db.library.set_conversion_if_unset.assert_called_once_with(
        _song("Abba/Gold/a.flac"), source=stored, reacquire=None if delivered else "sample rate under 38 kHz"
    )


@pytest.mark.spec("20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy")
@pytest.mark.proves(
    "When Lidarr has finished the download of that song and a scan has taken in the changed file, the same sound means that the new copy is the old one."
)
@pytest.mark.parametrize(
    ("source", "marked"),
    [
        (_SHORT, True),
        ("opus 92k 48kHz, lowpass 20.3kHz", True),  # converted by Lidarr before Nomarr saw it
        (_SHORT + NO_BETTER_COPY_SUFFIX, False),  # already marked
        (_SHORT + "; dismissed", False),
        (None, False),
    ],
)
def test_marking_a_song_changes_its_record_once_and_queues_its_file(
    monkeypatch: pytest.MonkeyPatch, source: str | None, marked: bool
) -> None:
    moves: list[tuple[list[SongIdentity], str, str]] = []
    monkeypatch.setattr(
        record, "transition_song_state", lambda _db, songs, old, new: moves.append((list(songs), old, new))
    )
    db = MagicMock()
    db.app.get_config_option.return_value = None
    db.library.get_conversion.return_value = (source, "x") if source is not None else None
    db.app.song_state_memberships.return_value = {}

    assert record.mark_no_better_copy(db, _song("a.opus")) is marked

    if marked:
        db.library.set_conversion.assert_called_once_with(
            _song("a.opus"), source=f"{source}{NO_BETTER_COPY_SUFFIX}", reacquire=None
        )
        assert moves == [([_song("a.opus")], STATE_WRITTEN, STATE_NOT_WRITTEN)]
    else:
        db.library.set_conversion.assert_not_called()
        assert moves == []


@pytest.mark.spec("20261226-060350-the-re-acquire-page-says-how-many-songs-it-leaves-out")
@pytest.mark.proves("The page gives the number of songs that have no better copy.")
def test_the_left_out_count_is_the_marked_songs_that_would_be_listed_with_the_switch_off() -> None:
    db = MagicMock()
    db.library.list_left_out_groups.return_value = [
        (_SHORT + NO_BETTER_COPY_SUFFIX, 3),
        ("flac 16-bit 44.1kHz" + NO_BETTER_COPY_SUFFIX, 5),  # the bars changed since: it would not be listed
    ]

    assert record.count_left_out(db, FormatPolicy()) == 3
    assert record.count_left_out(db, FormatPolicy(leave_out_no_better=False)) == 0  # then they are listed, not left out
