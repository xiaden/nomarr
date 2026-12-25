"""A song replaced by a re-import is scanned from the start.

A replacement row that starts as not_scanned stays so: every later scan skips the unchanged file, so
nothing would ever mark it.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.constants.file_states import STATE_NOT_HYDRATED, STATE_NOT_SCANNED, STATE_SCANNED
from nomarr.helpers.constants.seasons import MARK_CONFIRMED, MARK_REJECTED, MARK_SUGGESTED
from nomarr.helpers.dataclasses.season_dataclass import SeasonSuggestion
from nomarr.helpers.dataclasses.song_command_dataclass import SongReplacementInput, SongScanUpdate

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _with(db, state: str) -> set[str]:
    return {s.identity.normalized_path for s in db.library.list_songs_with_state(state)}


@pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
@pytest.mark.proves("when the audio is another one the song is imported and analysed again")
def test_replacement_row_is_scanned_and_still_owes_hydration(db, seed_data) -> None:
    old = seed_data["song_identities"][0]
    new = db.library.replace_song_for_reimport(
        old,
        SongReplacementInput(
            path=f"{old.library.root_path}/re-ripped.opus",
            scan=SongScanUpdate(
                normalized_path="re-ripped.opus", file_size=2048, modified_time=1797935212155, duration_seconds=181.0
            ),
        ),
    )
    # Spec: the replacement is scanned, not left at not_scanned for a scan that will never reach it.
    assert new.normalized_path in _with(db, STATE_SCANNED)
    assert new.normalized_path not in _with(db, STATE_NOT_SCANNED)
    # Spec: it owes hydration like any new song.
    assert new.normalized_path in _with(db, STATE_NOT_HYDRATED)


def _reimport(db, old):
    return db.library.replace_song_for_reimport(
        old,
        SongReplacementInput(
            path=f"{old.library.root_path}/{old.normalized_path}",
            scan=SongScanUpdate(
                normalized_path=old.normalized_path, file_size=2048, modified_time=1797935212155, duration_seconds=181.0
            ),
        ),
    )


@pytest.mark.spec("20261225-230703-a-person-s-decision-about-a-season-is-never-undone-by-nomarr")
@pytest.mark.proves("the decision moves along when the file is replaced by another recording")
def test_a_season_mark_the_user_decided_or_made_moves_to_the_replacement(db, seed_data) -> None:
    confirmed, rejected, own = seed_data["song_identities"]
    db.seasonal.set_marks([confirmed], season="christmas", status=MARK_CONFIRMED, source="tag", reason="genre")
    db.seasonal.set_marks([rejected], season="halloween", status=MARK_REJECTED, source="text")
    db.seasonal.set_marks([own], season="christmas", status=MARK_SUGGESTED, source="user")

    for song in (confirmed, rejected, own):
        _reimport(db, song)

    marks = [
        m for s in (MARK_CONFIRMED, MARK_REJECTED, MARK_SUGGESTED) for m in db.seasonal.list_marks(status=s, limit=9)[1]
    ]
    assert [(m.song, m.season, m.status, m.source, m.reason or None) for m in marks] == [
        (confirmed, "christmas", MARK_CONFIRMED, "tag", "genre"),
        (rejected, "halloween", MARK_REJECTED, "text", None),
        (own, "christmas", MARK_SUGGESTED, "user", None),
    ]

    # Spec: evidence read from the old file goes with it; the next seasonal scan looks at the new one.
    db.seasonal.set_marks([confirmed], season=None, status=None, source=None)
    db.seasonal.replace_suggestions([SeasonSuggestion(confirmed, "christmas", "tag", "genre", 1.0)])
    _reimport(db, confirmed)
    assert [m.song for m in db.seasonal.list_marks(status=MARK_SUGGESTED, limit=9)[1]] == [own]
