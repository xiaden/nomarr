"""Asking why a song has its moods is a read."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStream
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.workflows.calibration.explain_song_moods_wf import explain_song_moods_workflow

_STORE = "nomarr.components.ml.inference.ml_output_stream_store_comp"


@pytest.mark.unit
@pytest.mark.parametrize(
    "records",
    [[], [OutputStream(output_id="retired-output", output_index=0, values=[0.2])]],
    ids=["no stored outputs", "outputs of a retired head"],
)
@pytest.mark.spec("20261223-194624-reading-why-a-song-has-its-moods-leaves-the-song-unchanged")
@pytest.mark.proves(
    "a song whose stored outputs are missing or no longer match the registered heads is answered as not available and keeps its state."
)
def test_a_song_without_usable_outputs_is_not_available_and_keeps_its_state(records: list[OutputStream]) -> None:
    song = SongIdentity(library=LibraryIdentity(library_uuid="library-1"), normalized_path="a.flac")
    db = MagicMock()
    db.ml.list_output_streams_for_song.return_value = records
    db.ml.model_output_index_map.return_value = {"models/mood.onnx": {0: "current-output"}}
    head = SimpleNamespace(name="mood", model_path="models/mood.onnx", labels=["happy"])

    with (
        patch("nomarr.workflows.calibration.explain_song_moods_wf.discover_heads", return_value=[head]),
        patch(f"{_STORE}.transition_song_state") as transition,
    ):
        answer = explain_song_moods_workflow(db, "/models", song)

    assert answer["available"] is False
    transition.assert_not_called()
