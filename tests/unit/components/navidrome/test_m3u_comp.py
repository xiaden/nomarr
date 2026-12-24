"""M3U save stays inside an existing, populated library root."""

from __future__ import annotations

from pathlib import Path

import pytest

from nomarr.components.navidrome.m3u_comp import save_m3u

_SPEC = "20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    library = tmp_path / "music"
    library.mkdir()
    (library / "a.flac").write_bytes(b"x")
    return library


@pytest.mark.spec("20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or")
@pytest.mark.proves("The output folder resolves inside that root")
def test_saves_into_the_playlist_folder(root: Path) -> None:
    saved = save_m3u(str(root), "Playlists", "Mix", "#EXTM3U\n")
    assert Path(saved) == (root / "Playlists" / "Mix.m3u").resolve()
    assert Path(saved).read_text(encoding="utf-8") == "#EXTM3U\n"


@pytest.mark.spec(_SPEC)
@pytest.mark.parametrize("folder", ["../outside", "/tmp/elsewhere"])
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
def test_refuses_a_folder_outside_the_root(root: Path, folder: str) -> None:
    with pytest.raises(ValueError, match="inside the library root"):
        save_m3u(str(root), folder, "Mix", "#EXTM3U\n")
    assert not (root.parent / "outside").exists()


@pytest.mark.spec("20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or")
@pytest.mark.proves("so an unmounted share is refused rather than created")
def test_never_creates_a_missing_or_empty_root(tmp_path: Path) -> None:
    missing = tmp_path / "unmounted"
    with pytest.raises(OSError):
        save_m3u(str(missing), "Playlists", "Mix", "#EXTM3U\n")
    assert not missing.exists()

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(OSError):
        save_m3u(str(empty), "Playlists", "Mix", "#EXTM3U\n")
    assert list(empty.iterdir()) == []
