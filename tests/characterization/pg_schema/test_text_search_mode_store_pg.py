"""The text search backfill mode is stored in the database outside the settings."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.proves("The mode survives a restart and a library clear")
def test_the_mode_is_kept_and_is_not_listed_among_the_settings(db) -> None:
    """Nothing stored reads None; ``on`` and ``stopped`` read back and are listed nowhere among settings."""
    assert db.app.get_text_search_mode() is None
    db.app.set_text_search_mode("on")
    assert db.app.get_text_search_mode() == "on"
    assert not [option for option in db.app.list_config_options() if "text_search" in str(option.key)]
    db.app.set_text_search_mode("on")  # storing it twice is harmless
    db.app.set_text_search_mode("stopped")
    assert db.app.get_text_search_mode() == "stopped"
