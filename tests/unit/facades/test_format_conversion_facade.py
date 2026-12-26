"""Format conversion and tag clean replace or rewrite library files, so a no-write library refuses them."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.format_conversion import FormatConversionFacade
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.format_conversion_dto import FlaggedSong

_MAIN = "11111111-1111-4111-8111-111111111111"
_OTHER = "22222222-2222-4222-8222-222222222222"


@pytest.mark.spec("20261225-230718-a-library-that-writes-no-tags-is-not-converted")
@pytest.mark.proves("A library that writes no tags is not converted.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("method", ["start", "clean_tags"])
def test_a_library_set_not_to_change_files_is_refused(method: str) -> None:
    pipeline = MagicMock()
    facade = FormatConversionFacade(MagicMock(), pipeline, MagicMock())

    with pytest.raises(ValueError, match="not to change files"):
        getattr(facade, method)(Library(name="music", root_path="/music", file_write_mode="none"))

    pipeline.start_format_conversion.assert_not_called()
    pipeline.start_container_tag_clean.assert_not_called()


def _flagged(library: str, path: str, folder: str) -> FlaggedSong:
    return FlaggedSong(
        song=SongIdentity(LibraryIdentity(library), path),
        path=f"/music/{path}",
        reason="mp3 under 224k",
        source="mp3 128k",
        folder=folder,
        title=path,
        artist="Abba",
        album="",
        total_albums=5,
        total_songs=5,
        sendable_albums=5,
        sendable_songs=5,
        outcome=None,
        detail=None,
    )


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("A song that lies directly in the library's folder is an album of its own.")
@pytest.mark.unit
@pytest.mark.mocked
def test_each_root_song_is_an_album_with_a_key_unique_per_library_and_folder() -> None:
    rows = [
        _flagged(_MAIN, "one.mp3", "one.mp3"),
        _flagged(_MAIN, "two.mp3", "two.mp3"),
        _flagged(_MAIN, "three.mp3", "three.mp3"),
        _flagged(_MAIN, "Gold/a.mp3", "Gold"),
        _flagged(_MAIN, "Gold/b.mp3", "Gold"),
        _flagged(_MAIN, "Gold/c.mp3", "Gold"),
        _flagged(_OTHER, "Gold/a.mp3", "Gold"),
    ]
    db = MagicMock()
    db.library.list_reacquire.return_value = rows
    facade = FormatConversionFacade(db, MagicMock(), MagicMock())

    (group,) = facade.reacquire()

    assert [len(a.songs) for a in group.albums] == [1, 1, 1, 3, 1]
    assert [a.folder_key for a in group.albums] == [
        f"{_MAIN}:one.mp3",
        f"{_MAIN}:two.mp3",
        f"{_MAIN}:three.mp3",
        f"{_MAIN}:Gold",
        f"{_OTHER}:Gold",
    ]
    assert len({a.folder_key for a in group.albums}) == len(group.albums)


@pytest.mark.spec("20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note")
@pytest.mark.proves("The song's file is queued for a tag write, so the mark reaches the file.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("album", [False, True])
def test_dismissing_through_the_facade_marks_the_record_and_reports_the_songs_changed(
    monkeypatch: pytest.MonkeyPatch, album: bool
) -> None:
    from nomarr.facades import format_conversion
    from nomarr.helpers.song_locator_codec import encode_song_locator

    song = SongIdentity(LibraryIdentity(_MAIN, name="music", root_path="/music"), "a.mp3")
    db = MagicMock()
    db.library.get_library_by_uuid.return_value = Library(name="music", root_path="/music", library_uuid=_MAIN)
    called: list[SongIdentity] = []
    monkeypatch.setattr(format_conversion, "dismiss", lambda _db, s: called.append(s) or 1)
    monkeypatch.setattr(format_conversion, "dismiss_album", lambda _db, s: called.append(s) or 3)
    facade = FormatConversionFacade(db, MagicMock(), MagicMock())
    token = encode_song_locator(song)

    changed = facade.dismiss_reacquire_album(token) if album else facade.dismiss_reacquire(token)

    assert changed == (3 if album else 1)
    assert [s.normalized_path for s in called] == ["a.mp3"]


@pytest.mark.spec("20261226-060350-the-re-acquire-page-says-how-many-songs-it-leaves-out")
@pytest.mark.proves("The page gives the number of songs that have no better copy.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize(("leave_out", "count"), [(True, 3), (False, 0)])
def test_the_page_count_is_zero_while_the_switch_is_off(leave_out: bool, count: int) -> None:
    db = MagicMock()
    db.library.list_left_out_groups.return_value = [("flac 16-bit 22.05kHz; no better copy", 3)]
    config = MagicMock()
    config.get.side_effect = lambda key, default: (
        leave_out if key == "format_reacquire_leave_out_no_better" else default
    )

    assert FormatConversionFacade(db, MagicMock(), config).left_out_songs() == count
