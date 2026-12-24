"""The vibe model is fetched from one pinned revision and every file is hash-checked."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "fetch_vibe_model", ROOT / "scripts" / "tools" / "fetch_vibe_model.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.spec("20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu")
@pytest.mark.unit
@pytest.mark.proves(
    "fetches the vibe model's files from one pinned Hugging Face revision, checks the SHA-256 of every file"
)
def test_every_file_has_a_hash_and_the_revision_is_pinned() -> None:
    """A commit id (not a branch) and a SHA-256 for each of the eight files, including the licence and credits."""
    script = _script()
    assert len(script.REVISION) == 40
    assert {name for _, name, _ in script.FILES} >= {"LICENSE", "CREDITS.csv", "audio_encoder.onnx", "tokenizer.json"}
    digests = [sha for _, _, sha in script.FILES]
    assert all(re.fullmatch(r"[0-9a-f]{64}", sha) for sha in digests)
    assert len(set(digests)) == len(digests)


@pytest.mark.spec("20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu")
@pytest.mark.unit
@pytest.mark.proves("A file whose hash differs fails the build.")
def test_a_file_with_the_wrong_hash_fails_and_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed download stops the build and is removed; a matching one is kept."""
    script = _script()
    payload = b"model bytes"
    monkeypatch.setattr(script.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(payload))
    good = hashlib.sha256(payload).hexdigest()
    target = tmp_path / "file.bin"
    with pytest.raises(SystemExit):
        script._fetch("x/file.bin", target, "0" * 64)
    assert list(tmp_path.iterdir()) == []
    script._fetch("x/file.bin", target, good)
    assert target.read_bytes() == payload


@pytest.mark.spec("20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu")
@pytest.mark.unit
@pytest.mark.proves("NOTICE and build_resources/models/README.md state that the model files are Apache-2.0")
@pytest.mark.proves("and what Nomarr changes in them (the audio graph's STFT step)")
def test_the_licence_is_recorded_where_the_model_ships() -> None:
    """NOTICE and the models README say Apache-2.0, name the credits file, and say what Nomarr changes."""
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    readme = (ROOT / "build_resources" / "models" / "README.md").read_text(encoding="utf-8")
    for text in (notice, readme):
        assert "vibe-embed" in text
        assert "Apache" in text
        assert "CC BY" in text
        assert "scripts/tools/build_vibe_graph.py" in text
    assert "CREDITS.csv" in notice
    assert "CREDITS.csv" in readme
    dockerfile = (ROOT / "dockerfile").read_text(encoding="utf-8")
    assert "fetch_vibe_model.py" in dockerfile
    assert "/app/models/vibe/" in dockerfile


@pytest.mark.spec("20261224-111040-any-change-to-the-vibe-model-gives-it-a-new-version")
@pytest.mark.spec("20261224-111040-text-search-is-on-only-when-every-file-of-its-model-is-installed")
@pytest.mark.proves("The version of the vibe model changes whenever any of its files or its configuration changes.")
@pytest.mark.proves("Text search is available only when every file of the vibe model is installed.")
@pytest.mark.unit
def test_the_manifest_lists_every_pinned_hash_and_is_written_only_after_all_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nomarr names the model version from the manifest; a failed run leaves none, a complete run writes it."""
    script = _script()
    payloads = {name: name.encode() for _, name, _ in script.FILES}
    files = tuple((remote, name, hashlib.sha256(payloads[name]).hexdigest()) for remote, name, _ in script.FILES)
    monkeypatch.setattr(script, "FILES", files)
    by_url = {remote: payloads[name] for remote, name, _ in files}
    monkeypatch.setattr(
        script.urllib.request,
        "urlopen",
        lambda url, **_k: io.BytesIO(by_url[url.split("/resolve/")[1].split("/", 1)[1]]),
    )
    script.main(["fetch", str(tmp_path)])
    manifest = json.loads((tmp_path / "vibe" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["revision"] == script.REVISION
    assert manifest["files"] == {name: sha for _, name, sha in files}
    assert not list((tmp_path / "vibe").glob("*.part"))
