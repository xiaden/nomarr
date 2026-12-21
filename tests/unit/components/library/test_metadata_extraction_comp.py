"""Tests for common metadata extraction and tag persistence preparation."""

from __future__ import annotations

import pytest

from nomarr.components.library.metadata_extraction_comp import _apply_common_tag_fields


@pytest.mark.unit
def test_apply_common_fields_moves_isrc_into_namespace_tags() -> None:
    metadata = {"all_tags": {"title": '"Song"', "isrc": '["USRC17607839"]'}}

    _apply_common_tag_fields(metadata, "nom")

    assert metadata["nom_tags"] == {"isrc": '["USRC17607839"]'}
    assert "isrc" not in metadata["all_tags"]


@pytest.mark.spec("20261125-060719-external-modification-recovery-uses-fingerprint-evidence-and-explicit-da")
@pytest.mark.unit
def test_an_undecodable_file_raises_the_documented_runtime_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # Spec: compute_chromaprint_for_file raises RuntimeError when audio loading
    # fails (its docstring). Tag writes after an outside change and move detection
    # catch RuntimeError as "no fingerprint"; the loader's AudioLoadCrashError used
    # to escape them, so a write turned into write_failed and a scan batch broke.
    # Found by running the suite in the image, the only place with Essentia.
    from nomarr.components.library import metadata_extraction_comp as comp
    from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError

    def crash(path: object, target_sr: int) -> object:
        raise AudioLoadCrashError("Failed to decode audio: /music/song.mp3")

    monkeypatch.setattr(comp, "load_audio_mono", crash)
    with pytest.raises(RuntimeError, match="Failed to decode audio"):
        comp.compute_chromaprint_for_file("/music/song.mp3")  # type: ignore[arg-type]
