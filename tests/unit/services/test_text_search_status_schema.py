"""Every field of the text search status is required, so the generated TypeScript types are not optional."""

from __future__ import annotations

import pytest

from nomarr.interfaces.api.types.text_search_types import TextSearchBackfill, TextSearchLibrary, TextSearchStatus


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.unit
def test_every_field_of_the_text_search_status_is_required() -> None:
    """The service always sends them all; a default would make the UI's generated types optional."""
    for model in (TextSearchStatus, TextSearchLibrary, TextSearchBackfill):
        schema = model.model_json_schema()
        assert set(schema["required"]) == set(schema["properties"]), model.__name__
