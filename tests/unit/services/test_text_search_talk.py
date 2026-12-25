"""Which songs are talk: the service embeds the ten descriptions once and caches the set until the vectors change."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.helpers.constants.text_search import MUSIC_PROMPTS, TALK_MARGIN, TALK_PROMPTS, VIBE_BACKBONE
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.services.text_search_svc import TextSearchService

_FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]
_SKIT = SongIdentity(library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="s")
_SCORING = "The text search model scores each track against five descriptions of talk and five of music."
_NO_VECTOR = "A track without a vector made by the installed model is never talk."
_RECOMPUTED = "The set is worked out again when the vectors change."
_NO_MODEL = "Without the text search model nothing is taken for talk."
_SPEC_CSR = "20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes"
_SPEC_TALK = "20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-"


def _service(*, installed: bool = True, vectors: int = 5, last_updated: int = 1) -> tuple[TextSearchService, MagicMock]:
    db = MagicMock()
    db.ml.cold_vector_signature.return_value = ColdVectorSignature(count=vectors, last_updated_ms=last_updated)
    db.ml.talk_songs.return_value = frozenset({_SKIT})
    service = TextSearchService(db, MagicMock(), lambda: "models")
    service.embed_query = MagicMock(side_effect=lambda query: np.full(2, float(len(query))))  # type: ignore[method-assign]
    patcher = patch.object(TextSearchService, "files", return_value=_FILES if installed else None)
    patcher.start()
    return service, db


@pytest.fixture(autouse=True)
def _unpatch() -> object:
    yield
    patch.stopall()


@pytest.mark.spec(_SPEC_TALK)
@pytest.mark.proves(_SCORING)
@pytest.mark.unit
def test_the_ten_descriptions_are_embedded_once_and_scored_with_the_margin() -> None:
    service, db = _service()
    assert service.talk_songs() == frozenset({_SKIT})
    embedded = [call.args[0] for call in service.embed_query.call_args_list]  # type: ignore[attr-defined]
    assert embedded == [*TALK_PROMPTS, *MUSIC_PROMPTS]
    backbone, tag, talk, music, margin = db.ml.talk_songs.call_args.args
    assert (backbone, tag, len(talk), len(music), margin) == (
        VIBE_BACKBONE,
        "vibe:t",
        5,
        5,
        TALK_MARGIN,
    )


@pytest.mark.spec(_SPEC_TALK)
@pytest.mark.proves(_RECOMPUTED)
@pytest.mark.unit
def test_the_set_is_kept_until_the_vectors_change_and_the_descriptions_are_not_embedded_again() -> None:
    service, db = _service()
    service.talk_songs()
    service.talk_songs()
    assert db.ml.talk_songs.call_count == 1

    db.ml.cold_vector_signature.return_value = ColdVectorSignature(count=6, last_updated_ms=2)
    db.ml.talk_songs.return_value = frozenset()
    assert service.talk_songs() == frozenset()
    assert db.ml.talk_songs.call_count == 2
    assert service.embed_query.call_count == 10  # type: ignore[attr-defined]


@pytest.mark.spec(_SPEC_TALK)
@pytest.mark.proves(_RECOMPUTED)
@pytest.mark.unit
def test_a_new_model_version_works_the_set_out_again() -> None:
    service, db = _service()
    service.talk_songs()
    other = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:u")  # type: ignore[arg-type]
    with patch.object(TextSearchService, "files", return_value=other):
        service.talk_songs()
    assert [call.args[1] for call in db.ml.talk_songs.call_args_list] == ["vibe:t", "vibe:u"]
    assert service.embed_query.call_count == 20  # type: ignore[attr-defined]


@pytest.mark.spec("20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk")
@pytest.mark.proves(_NO_MODEL)
@pytest.mark.unit
def test_without_the_model_nothing_is_talk_and_the_encoder_is_not_loaded() -> None:
    service, db = _service(installed=False)
    assert service.talk_songs() == frozenset()
    service.embed_query.assert_not_called()  # type: ignore[attr-defined]
    db.ml.talk_songs.assert_not_called()


@pytest.mark.spec(_SPEC_TALK)
@pytest.mark.proves(_NO_VECTOR)
@pytest.mark.unit
def test_without_vectors_the_set_is_empty_and_the_encoder_is_not_loaded() -> None:
    service, db = _service(vectors=0)
    assert service.talk_songs() == frozenset()
    service.embed_query.assert_not_called()  # type: ignore[attr-defined]
    db.ml.talk_songs.assert_not_called()


@pytest.mark.spec("20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk")
@pytest.mark.proves(_NO_MODEL)
@pytest.mark.unit
def test_a_failing_model_gives_an_empty_set_with_a_traceback_in_the_log(caplog: pytest.LogCaptureFixture) -> None:
    service, db = _service()
    service.embed_query.side_effect = RuntimeError("model broke")  # type: ignore[attr-defined]
    with caplog.at_level("ERROR"):
        assert service.talk_songs() == frozenset()
    assert any(record.exc_info for record in caplog.records)
    db.ml.talk_songs.assert_not_called()
    # The next call tries again rather than remembering the failure.
    service.embed_query.side_effect = lambda _text: np.ones(2)  # type: ignore[attr-defined]
    assert service.talk_songs() == frozenset({_SKIT})


@pytest.mark.spec(_SPEC_TALK)
@pytest.mark.proves(_NO_VECTOR)
@pytest.mark.unit
def test_a_database_error_is_not_swallowed() -> None:
    service, db = _service()
    db.ml.talk_songs.side_effect = OSError("database down")
    with pytest.raises(OSError, match="database down"):
        service.talk_songs()
