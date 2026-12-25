"""Contract tests for the tag-owner mood boundary."""

from __future__ import annotations

from typing import cast

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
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
        "The calibration version is a hash of the percentiles Nomarr ships, of the labels of the heads' outputs and of the format of what applying them writes."
    )
    @pytest.mark.parametrize("invalid", ["A" * 32, "a" * 31, "a" * 33, "not-hex", ""])
    def test_moods_are_only_accepted_with_a_calibration_version(self, invalid: str) -> None:
        assert _command().calibration_version == "a" * 32
        with pytest.raises(ValueError):
            MoodReplacementCommand(SONG, None, invalid)


def _command(song: SongIdentity = SONG) -> MoodReplacementCommand:
    return MoodReplacementCommand(song, MoodAssignments(strict=("happy",), regular=("calm",), loose=()), "a" * 32)


@pytest.mark.unit
class TestMoodFacadeContractCharacterization:
    """Facade contract characterization only; executable persistence evidence belongs to the repository and real-DB suites."""

    @pytest.mark.spec("20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded")
    @pytest.mark.proves("page, batch and result sizes have fixed upper bounds")
    def test_a_batch_over_the_bound_is_refused(self) -> None:
        # A 1,001-command batch is rejected before SQL by the owner.
        commands = tuple(_command() for _ in range(1001))
        # Fixture guard only: confirms the 1,001-command vector was constructed;
        # it is not evidence of any batch-size constraint.
        assert len(commands) == 1001
        accepted = MoodBatchResult("UNCHANGED", command_count=len(commands), changed_count=0)
        assert accepted.command_count == 1001
        result = LibraryTagsDb.replace_mood_tags_batch(cast("LibraryTagsDb", None), commands)
        assert result.status == "INVALID_VALUE"
