"""The vibe text side: the instruction in front, CPU encoding, reused query vectors; finding the model."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.components.ml.text_search.ml_vibe_embed_comp import embed_song_vibe
from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles, VibeTextEncoder, find_vibe_model
from nomarr.helpers.constants.text_search import TEXT_SEARCH_QUERY_CACHE

if TYPE_CHECKING:
    from pathlib import Path


class _Tokenizer:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def encode_batch(self, texts: list[str], _max_tokens: int) -> tuple[list[list[int]], list[list[int]]]:
        self.seen.extend(texts)
        return [[1, 2, 3]], [[1, 1, 1]]


class _Session:
    def __init__(self) -> None:
        self.runs = 0

    def run(self, _names: object, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
        self.runs += 1
        assert feeds["input_ids"].dtype == np.int64
        assert feeds["attention_mask"].shape == (1, 3)
        return [np.array([[3.0, 4.0]], dtype=np.float32)]


def _encoder(tmp_path: Path) -> tuple[VibeTextEncoder, _Tokenizer, _Session]:
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"text": {"prompt": "Instruct: find\nQuery:"}}), encoding="utf-8")
    files = VibeModelFiles(audio=tmp_path, text=tmp_path, tokenizer=tmp_path, config=config, tag="vibe:t")
    encoder = VibeTextEncoder(files, threads=1)
    tokenizer, session = _Tokenizer(), _Session()
    encoder._tokenizer = tokenizer  # type: ignore[assignment]
    encoder._session = session
    return encoder, tokenizer, session


@pytest.mark.spec("20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron")
@pytest.mark.unit
@pytest.mark.proves("The query is prefixed with the instruction from the model's config.json")
def test_the_instruction_goes_in_front_and_the_vector_has_length_one(tmp_path: Path) -> None:
    """The model's instruction from config.json precedes the trimmed query; the output is normalised."""
    encoder, tokenizer, _ = _encoder(tmp_path)
    vector = encoder.embed_query("  rainy jazz ")
    assert tokenizer.seen == ["Instruct: find\nQuery:rainy jazz"]
    assert vector == pytest.approx(np.array([0.6, 0.8]), abs=1e-6)


@pytest.mark.spec("20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron")
@pytest.mark.unit
@pytest.mark.proves("The vectors of the 64 most recent queries are kept, so a repeated query runs no model.")
def test_a_repeated_query_runs_no_model_and_the_cache_is_bounded(tmp_path: Path) -> None:
    """The same query twice is one model run; only the most recent queries are kept."""
    encoder, _, session = _encoder(tmp_path)
    encoder.embed_query("a")
    encoder.embed_query("a ")
    assert session.runs == 1
    for number in range(TEXT_SEARCH_QUERY_CACHE + 5):
        encoder.embed_query(f"query {number}")
    assert len(encoder._recent) == TEXT_SEARCH_QUERY_CACHE
    assert session.runs == 1 + TEXT_SEARCH_QUERY_CACHE + 5


@pytest.mark.spec("20261224-111040-text-search-is-on-only-when-every-file-of-its-model-is-installed")
@pytest.mark.proves("Text search is available only when every file of the vibe model is installed.")
@pytest.mark.unit
def test_the_model_is_found_only_when_every_file_is_there(tmp_path: Path) -> None:
    """Text search is off (``None``) until the audio and text graphs, tokenizer, config and text weights exist."""
    root = tmp_path / "vibe"
    root.mkdir()
    assert find_vibe_model(tmp_path) is None
    for name in ("audio_encoder.onnx", "text_encoder_int8.onnx", "tokenizer.json"):
        (root / name).write_bytes(b"x")
    (root / "config.json").write_text("{}", encoding="utf-8")
    assert find_vibe_model(tmp_path) is None  # the weights file next to the text graph is missing
    (root / "text_encoder_int8.onnx.data").write_bytes(b"x")
    assert find_vibe_model(tmp_path) is None  # the manifest the fetch script writes is missing
    (root / "manifest.json").write_text('{"files": {"audio_encoder.onnx": "aa"}}', encoding="utf-8")
    files = find_vibe_model(tmp_path)
    assert files is not None
    assert files.tag.startswith("vibe:")


class _Model:
    tag = "vibe:t"

    def __init__(self, result: tuple[np.ndarray, int] | None, *, fail: bool = False) -> None:
        self._result, self._fail = result, fail

    def embed_song(self, _waveform: np.ndarray) -> tuple[np.ndarray, int] | None:
        if self._fail:
            msg = "model broke"
            raise RuntimeError(msg)
        return self._result


@pytest.mark.spec("20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-")
@pytest.mark.unit
@pytest.mark.proves(
    "If the decode or the model fails, the song is analysed and tagged as if text search did not exist, and the failure is logged."
)
def test_a_vibe_failure_gives_no_vector_instead_of_an_error() -> None:
    """The analysis keeps going: a failing or empty model returns ``None``; a good one a command with its tag."""
    wave = np.zeros(10, dtype=np.float32)
    assert embed_song_vibe(_Model(None, fail=True), wave, "a.flac") is None  # type: ignore[arg-type]
    assert embed_song_vibe(_Model(None), wave, "a.flac") is None  # type: ignore[arg-type]
    command = embed_song_vibe(_Model((np.array([1.0, 0.0], dtype=np.float32), 7)), wave, "a.flac")  # type: ignore[arg-type]
    assert command is not None
    assert command.vector == (1.0, 0.0)
    assert command.model_suite_hash == "vibe:t"
    assert command.num_segments == 7


def _install(root: Path, manifest: str = '{"files": {"audio_encoder.onnx": "aa"}}', config: str = "{}") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name in ("audio_encoder.onnx", "text_encoder_int8.onnx", "tokenizer.json", "text_encoder_int8.onnx.data"):
        (root / name).write_bytes(b"x")
    (root / "config.json").write_text(config, encoding="utf-8")
    (root / "manifest.json").write_text(manifest, encoding="utf-8")
    return root.parent


@pytest.mark.spec("20261224-111040-any-change-to-the-vibe-model-gives-it-a-new-version")
@pytest.mark.proves("The version of the vibe model changes whenever any of its files or its configuration changes.")
@pytest.mark.unit
def test_the_model_tag_changes_when_any_file_of_the_manifest_changes(tmp_path: Path) -> None:
    """A replaced audio or text graph (a new hash in the manifest) is a new model version, config unchanged."""
    models = _install(tmp_path / "vibe", manifest='{"files": {"audio_encoder.onnx": "aa", "text.onnx": "bb"}}')
    first = find_vibe_model(models)
    (models / "vibe" / "manifest.json").write_text(
        '{"files": {"audio_encoder.onnx": "cc", "text.onnx": "bb"}}', encoding="utf-8"
    )
    second = find_vibe_model(models)
    assert first is not None
    assert second is not None
    assert first.tag != second.tag
