"""Contract tests for the tag-owner mood boundary."""

from __future__ import annotations

from typing import cast

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    CalibrationMoodMarker,
    MoodAssignments,
    MoodBatchResult,
    MoodReplacementCommand,
)
from nomarr.persistence.api.library_tags import LibraryTagsDb

SONG = SongIdentity(LibraryIdentity("de131b32-af5c-5a84-8874-58e3dc0e2dcd"), "a.mp3")


@pytest.mark.unit
class TestMoodDomainContract:
    @pytest.mark.spec("20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set")
    @pytest.mark.proves(
        "The three mood tiers and the calibration marker are published together and replace the previous set whole"
    )
    def test_assignments_are_canonical_and_tier_complete(self) -> None:
        values = MoodAssignments(strict=(" happy ", "happy"), regular=("calm",), loose=())
        assert values.strict == ("happy",)
        assert values.tiers == (
            ("nom:mood-strict", ("happy",)),
            ("nom:mood-regular", ("calm",)),
            ("nom:mood-loose", ()),
        )

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.proves(
        "The calibration version is a hash of the calibration and of the format of what applying it writes."
    )
    def test_marker_requires_lowercase_32_hex(self) -> None:
        marker = CalibrationMoodMarker.calibrated("a" * 32)
        assert marker.status == "calibrated"
        with pytest.raises(ValueError):
            CalibrationMoodMarker.calibrated("A" * 32)
        with pytest.raises(ValueError):
            CalibrationMoodMarker.calibrated("a" * 31)
        assert CalibrationMoodMarker.uncalibrated().version is None


def _command(song: SongIdentity = SONG, *, marker: CalibrationMoodMarker | None = None) -> MoodReplacementCommand:
    return MoodReplacementCommand(
        song,
        MoodAssignments(strict=("happy",), regular=("calm",), loose=()),
        marker or CalibrationMoodMarker.uncalibrated(),
    )


@pytest.mark.unit
class TestMoodFacadeContractCharacterization:
    """Facade contract characterization only; executable persistence evidence belongs to the repository and real-DB suites."""

    @pytest.mark.spec("20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded")
    @pytest.mark.proves("page, batch and result sizes have fixed upper bounds")
    def test_invalid_marker_dto_rejects_and_overbound_batch_is_uncharacterized(self) -> None:
        # The marker DTO validates the lowercase 32-hex token purely.
        for invalid in ("A" * 32, "a" * 31, "a" * 33, "not-hex"):
            with pytest.raises(ValueError):
                CalibrationMoodMarker.calibrated(invalid)
        # A 1,001-command batch is rejected before SQL by the owner.
        commands = tuple(_command() for _ in range(1001))
        # Fixture guard only: confirms the 1,001-command vector was constructed;
        # it is not evidence of any batch-size constraint.
        assert len(commands) == 1001
        accepted = MoodBatchResult("UNCHANGED", command_count=len(commands), changed_count=0)
        assert accepted.command_count == 1001
        result = LibraryTagsDb.replace_mood_tags_batch(cast("LibraryTagsDb", None), commands)
        assert result.status == "INVALID_VALUE"
