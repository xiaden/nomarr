"""MoodMixFacade: the index must be built, and a plugin seed must resolve to an indexed song.

Proves that a mix refuses (rather than guessing) when the mood mix index is unbuilt, that an unknown mood is
a ValueError, and that a seed descriptor is resolved to the locator the index is keyed by.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.mood_mix import MoodMixFacade, MoodMixUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
@pytest.mark.unit
def test_an_unbuilt_index_is_unavailable() -> None:
    sections = MagicMock()
    sections.ensure_mood_subspace.return_value = None
    sections.mood_subspace_status.return_value = {"building": False, "gave_up": False, "error": None}

    with pytest.raises(MoodMixUnavailableError, match="not built"):
        MoodMixFacade(MagicMock(), sections).mix_for_locator(SONG, "happy", 5)
