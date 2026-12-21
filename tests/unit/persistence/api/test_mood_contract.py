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
    @pytest.mark.spec("20261221-073410-mood-tier-values-are-trimmed-deduplicated-and-always-fully-represented")
    def test_assignments_are_canonical_and_tier_complete(self) -> None:
        values = MoodAssignments(strict=(" happy ", "happy"), regular=("calm",), loose=())
        assert values.strict == ("happy",)
        assert values.tiers == (
            ("nom:mood-strict", ("happy",)),
            ("nom:mood-regular", ("calm",)),
            ("nom:mood-loose", ()),
        )

    @pytest.mark.spec("20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-")
    def test_marker_requires_lowercase_32_hex(self) -> None:
        marker = CalibrationMoodMarker.calibrated("a" * 32)
        assert marker.status == "calibrated"
        with pytest.raises(ValueError):
            CalibrationMoodMarker.calibrated("A" * 32)
        with pytest.raises(ValueError):
            CalibrationMoodMarker.calibrated("a" * 31)
        assert CalibrationMoodMarker.uncalibrated().version is None


@pytest.mark.unit
class TestMoodShareContract:
    """share per head, as a whole percent, only for the classes in helpers/constants/head_shares (so cleanup
    and the owner agree on names).
    """

    @pytest.mark.spec("20261221-073410-a-mood-replacement-carries-optional-whole-percent-shares-published-as-on")
    def test_shares_are_sorted_and_become_one_tag_each_after_the_tiers(self) -> None:
        values = MoodAssignments(strict=("happy",), shares=(("sad", 3), ("happy", 38)))
        assert values.shares == (("happy", 38), ("sad", 3))
        assert values.tags[3:] == (("nom:share-happy", ("38",)), ("nom:share-sad", ("3",)))
        assert values.tags[:3] == values.tiers

    @pytest.mark.spec("20261221-073410-a-mood-replacement-carries-optional-whole-percent-shares-published-as-on")
    @pytest.mark.parametrize(
        "shares",
        [
            (("joy", 10),),  # not a known head class
            (("happy", 101),),
            (("happy", -1),),
            (("happy", 38.5),),  # whole percents only
            (("happy", True),),
            (("happy", 10), ("happy", 20)),  # one share per class
        ],
    )
    def test_invalid_shares_are_rejected(self, shares: tuple[tuple[str, object], ...]) -> None:
        with pytest.raises(ValueError, match="share"):
            MoodAssignments(shares=shares)  # type: ignore[arg-type]


# Facade contract characterization fixtures. These tests intentionally model the
# frozen boundary without claiming repository or PostgreSQL runtime evidence.
MOOD_TIERS = ("nom:mood-strict", "nom:mood-regular", "nom:mood-loose")
PUBLIC_FORBIDDEN = {
    "id",
    "song_id",
    "library_id",
    "row",
    "sql",
    "session",
    "path",
    "uuid",
    "marker_token",
    "credentials",
    "constraint",
    "raw_payload",
}
EXPECTED_STATUSES = {
    "UPDATED",
    "UNCHANGED",
    "MISSING_LOCATOR",
    "INVALID_VALUE",
    "INFRA_FAILURE",
    "AMBIGUOUS_COMMIT",
}


def _command(song: SongIdentity = SONG, *, marker: CalibrationMoodMarker | None = None) -> MoodReplacementCommand:
    return MoodReplacementCommand(
        song,
        MoodAssignments(strict=("happy",), regular=("calm",), loose=()),
        marker or CalibrationMoodMarker.uncalibrated(),
    )


@pytest.mark.unit
class TestMoodFacadeContractCharacterization:
    """Facade contract characterization only; executable persistence evidence belongs to the repository and real-DB suites."""

    @pytest.mark.spec("20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags")
    def test_only_three_literal_mood_tiers_are_owned(self) -> None:
        mood = MoodAssignments(strict=("happy",), regular=(), loose=("calm",))
        owned = {name for name, _values in mood.tiers}
        assert owned == set(MOOD_TIERS)
        assert MoodAssignments(strict=()).tiers == tuple((tier, ()) for tier in MOOD_TIERS)
        assert MoodReplacementCommand(SONG, None, CalibrationMoodMarker.uncalibrated()).assignments is None

    @pytest.mark.spec("20261221-073410-mood-tier-values-are-trimmed-deduplicated-and-always-fully-represented")
    def test_canonicalization_collapses_repeated_tier_values(self) -> None:
        values = MoodAssignments(strict=(" happy ", "happy", "happy"), regular=(" calm ",), loose=())
        assert values.strict == ("happy",)
        assert values.regular == ("calm",)
        assert values.tiers == (
            ("nom:mood-strict", ("happy",)),
            ("nom:mood-regular", ("calm",)),
            ("nom:mood-loose", ()),
        )
        assert _command() == _command()

    @pytest.mark.spec("20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs")
    def test_duplicate_locator_policy_rejects_any_repeat(self) -> None:
        same = _command()
        # Independently constructed but value-identical commands: genuine
        # dataclass equality, not an object compared to itself.
        independently_identical = (
            _command(),
            MoodReplacementCommand(
                SONG,
                MoodAssignments(strict=("happy",), regular=("calm",), loose=()),
                CalibrationMoodMarker.uncalibrated(),
            ),
        )
        conflicting = (
            same,
            MoodReplacementCommand(SONG, MoodAssignments(strict=("sad",)), same.marker),
        )
        assert independently_identical[0] == independently_identical[1]
        assert conflicting[0] != conflicting[1]
        # The owner rejects ANY repeated locator before SQL, including
        # value-identical duplicates; it never folds them.
        with pytest.raises((TypeError, ValueError)):
            LibraryTagsDb._normalize_mood_commands(conflicting)
        with pytest.raises((TypeError, ValueError)):
            LibraryTagsDb._normalize_mood_commands(independently_identical)

    @pytest.mark.spec("20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-")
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
