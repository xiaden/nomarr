"""A decoder that crashes takes its helper process with it, not the application.

The stand-in decoder dies from a real SIGSEGV in the helper; Essentia is not needed.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from nomarr.components.library import metadata_extraction_comp, move_detection_comp
from nomarr.components.ml.audio.ml_decode_process_comp import DecodeProcesses
from nomarr.helpers.dto.path_dto import LibraryPath

pytestmark = pytest.mark.spec("20261229-225131-a-crash-in-the-audio-decoder-never-ends-the-application")

_PROJECT_ROOT = Path(__file__).resolve().parents[5]


_damaged: list[str] = []  # set in a helper that decoded a damaging file


def decode_or_crash(path: str) -> tuple[str, float]:
    """Stand-in for the decoder; runs in the helper process."""
    name = Path(path).stem
    if name.startswith("crash") or _damaged:
        os.kill(os.getpid(), signal.SIGSEGV)
    if name.startswith("damaging"):
        _damaged.append(name)
        raise RuntimeError(f"Failed to decode audio: {path}")
    return f"fingerprint of {name}", float(len(name))


@pytest.fixture(autouse=True)
def stand_in_decoder(monkeypatch: pytest.MonkeyPatch) -> None:
    processes = DecodeProcesses(decode_or_crash, idle_seconds=2)
    monkeypatch.setattr(metadata_extraction_comp, "fingerprint_processes", processes)


def _entries(root: Path, *names: str) -> list[dict[str, object]]:
    for name in names:
        (root / f"{name}.flac").touch()
    return [{"path": str(root / f"{name}.flac")} for name in names]


@pytest.mark.proves("The file counts as one that cannot be decoded, and the job it was part of goes on")
def test_a_crash_is_blamed_on_its_file_only_and_later_batches_work(tmp_path: Path) -> None:
    library = SimpleNamespace(name="music", root_path=str(tmp_path))
    good = ["a", "bb", "ccc", "dddd", "eeeee", "ffffff", "ggggggg"]
    names = [good[0], "crash-1", *good[1:4], "crash-22", *good[4:]]
    entries = _entries(tmp_path, *names)

    fingerprints = move_detection_comp.fingerprint_new_files(entries, library)  # type: ignore[arg-type]

    assert fingerprints == {
        entry["path"]: None if "crash" in name else f"fingerprint of {name}"
        for name, entry in zip(names, entries, strict=True)
    }
    assert [entry.get("duration_seconds") for entry in entries] == [
        None if "crash" in name else float(len(name)) for name in names
    ]
    later = _entries(tmp_path, "later", "latest")
    assert list(move_detection_comp.fingerprint_new_files(later, library).values()) == [  # type: ignore[arg-type]
        "fingerprint of later",
        "fingerprint of latest",
    ]


@pytest.mark.proves("The file counts as one that cannot be decoded")
def test_a_crash_reaches_the_caller_as_an_undecodable_file(tmp_path: Path) -> None:
    def library_path(name: str) -> LibraryPath:
        return LibraryPath(relative=name, absolute=tmp_path / name, library_id=None, status="valid")

    with pytest.raises(RuntimeError, match=r"crashed \(exit code -11\)"):
        metadata_extraction_comp.compute_chromaprint_for_file(library_path("crash.flac"))

    assert metadata_extraction_comp.compute_chromaprint_for_file(library_path("next.flac")) == "fingerprint of next"

    # A failure can leave damage that only crashes the next decode: that file must not pay for it.
    with pytest.raises(RuntimeError, match="Failed to decode audio"):
        metadata_extraction_comp.compute_chromaprint_for_file(library_path("damaging.flac"))
    assert metadata_extraction_comp.compute_chromaprint_for_file(library_path("after.flac")) == "fingerprint of after"


# The application's real startup, stopped where it would build the application.
_START_UP_TO_THE_APPLICATION = """
import runpy, sys, types

def application(name):
    try:
        import essentia.standard
    except ImportError:
        raise SystemExit(0)
    raise SystemExit("essentia can be imported in the application process")

app = types.ModuleType("nomarr.app")
app.__getattr__ = application
sys.modules["nomarr.app"] = app
runpy.run_module("nomarr.start", run_name="__main__")
"""


@pytest.mark.proves("A crash of the native audio decoder on any file does not end the application process.")
def test_the_application_process_cannot_load_the_native_decoder(tmp_path: Path) -> None:
    package = tmp_path / "essentia"
    package.mkdir()
    (package / "__init__.py").touch()
    (package / "standard.py").touch()
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(tmp_path), str(_PROJECT_ROOT)])}

    done = subprocess.run(
        [sys.executable, "-c", _START_UP_TO_THE_APPLICATION],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert done.returncode == 0, done.stderr
