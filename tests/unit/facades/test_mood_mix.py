"""MoodMixFacade: the index must be built, and a plugin seed must resolve to an indexed song.

Proves that a mix refuses (rather than guessing) when the mood mix index is unbuilt, that an unknown mood is
a ValueError, and that a seed descriptor is resolved to the locator the index is keyed by.

"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades import mood_mix
from nomarr.facades.mood_mix import MoodMixFacade, MoodMixUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator

SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)


@pytest.mark.unit
def test_an_unbuilt_index_is_unavailable() -> None:
    sections = MagicMock()
    sections.get_mood_subspace.return_value = None

    with pytest.raises(MoodMixUnavailableError, match="not built"):
        MoodMixFacade(MagicMock(), sections).mix_for_locator(SONG, "happy", 5)


@pytest.mark.unit
def test_a_descriptor_is_resolved_to_the_indexed_locator(monkeypatch: pytest.MonkeyPatch) -> None:
    sections = MagicMock()
    sections.get_mood_subspace.return_value = "INDEX"
    monkeypatch.setattr(mood_mix, "resolve_seed_descriptor_to_file", lambda _db, _seed: (encode_song_locator(SONG), ""))
    calls: list[tuple] = []
    monkeypatch.setattr(mood_mix, "find_mood_mix", lambda *args: calls.append(args) or [])

    config = MagicMock()
    config.get.side_effect = lambda key, default=None: 0.3 if key == "pp_artist_repeat_step" else default

    MoodMixFacade("db", sections, config).mix_for_descriptor({"title": "T", "artist": "A"}, "party", 3)  # type: ignore[arg-type]

    # The artist spread set in Settings reaches the mix to the step in Settings).
    assert calls == [(SONG, "party", 3, "INDEX", "db", 0.3)]


@pytest.mark.unit
def test_an_unresolved_descriptor_and_an_unknown_mood_are_value_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    facade = MoodMixFacade(MagicMock(), MagicMock())
    monkeypatch.setattr(mood_mix, "resolve_seed_descriptor_to_file", lambda _db, _seed: (None, "descriptor_unresolved"))

    with pytest.raises(ValueError, match="could not be resolved"):
        facade.mix_for_descriptor({"title": "T", "artist": "A"}, "happy", 3)
    with pytest.raises(ValueError, match="Unknown mood"):
        facade.mix_for_descriptor({"title": "T", "artist": "A"}, "gloomy", 3)
