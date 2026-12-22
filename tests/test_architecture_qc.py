"""Architecture gates that import-linter cannot express on its own.

Layer direction is enforced by the import-linter contracts in pyproject.toml
(see docs/dev/architecture.md); this module runs them and adds the one rule
they cannot: Essentia is imported only where audio is decoded.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOMARR_DIR = PROJECT_ROOT / "nomarr"
ESSENTIA_MODULES = {
    NOMARR_DIR / "components" / "ml" / "audio" / "ml_audio_comp.py",
    NOMARR_DIR / "components" / "ml" / "audio" / "ml_preprocess_comp.py",
}


@pytest.mark.spec("20261221-061056-nomarr-preserves-enforced-dependency-layer-boundaries")
@pytest.mark.code_smell
def test_import_linter_contracts() -> None:
    """The layer direction is described in docs/dev/architecture.md."""
    venv_lint = PROJECT_ROOT / ".venv" / "bin" / "lint-imports"
    binary = str(venv_lint) if venv_lint.exists() else shutil.which("lint-imports")
    if binary is None:
        pytest.skip("import-linter not installed")
    proc = subprocess.run([binary, "--config", "pyproject.toml"], cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-20:])


@pytest.mark.spec("20261222-034755-essentia-stays-behind-the-two-audio-modules")
@pytest.mark.code_smell
def test_essentia_is_only_imported_where_audio_is_decoded() -> None:
    """ADR-035: Essentia is the audio DSP backend only; the dev venv has no Essentia."""
    pattern = re.compile(r"^\s*(import\s+essentia|from\s+essentia)", re.MULTILINE)
    offenders = [
        str(path.relative_to(PROJECT_ROOT))
        for path in NOMARR_DIR.rglob("*.py")
        if path not in ESSENTIA_MODULES and pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


@pytest.mark.code_smell
@pytest.mark.spec("20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci")
def test_no_dead_code() -> None:
    """Settings and allowlist: [tool.vulture], vulture_allowlist.py."""
    venv_vulture = PROJECT_ROOT / ".venv" / "bin" / "vulture"
    binary = str(venv_vulture) if venv_vulture.exists() else shutil.which("vulture")
    # A gate that skips when its tool is missing passes silently; vulture is a dev dependency, so require it.
    assert binary is not None, "vulture is not installed; run uv sync (it is in the dev group)"
    proc = subprocess.run([binary], cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, "dead code found:\n" + (proc.stdout + proc.stderr).strip()
