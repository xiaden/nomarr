"""Architecture gates that import-linter cannot express on its own.

Layer direction is enforced by the import-linter contracts in pyproject.toml
(see docs/dev/architecture.md); this module runs them and adds the rules
they cannot: Essentia is imported only where audio is decoded, and external
programs never run through a shell.
"""

from __future__ import annotations

import ast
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
@pytest.mark.proves("Violations remain detectable by the repository's import-linter contracts.")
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
@pytest.mark.proves("Only ml_audio_comp.py and ml_preprocess_comp.py import Essentia")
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
@pytest.mark.proves("Vulture runs as a CI check with the settings in pyproject.toml and must report nothing.")
def test_no_dead_code() -> None:
    """Settings and allowlist: [tool.vulture], vulture_allowlist.py."""
    venv_vulture = PROJECT_ROOT / ".venv" / "bin" / "vulture"
    binary = str(venv_vulture) if venv_vulture.exists() else shutil.which("vulture")
    # A gate that skips when its tool is missing passes silently; vulture is a dev dependency, so require it.
    assert binary is not None, "vulture is not installed; run uv sync (it is in the dev group)"
    proc = subprocess.run([binary], cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, "dead code found:\n" + (proc.stdout + proc.stderr).strip()


_SHELL_FUNCTIONS = {("os", "system"), ("os", "popen"), ("asyncio", "create_subprocess_shell")}
_SUBPROCESS_FUNCTIONS = {"run", "Popen", "call", "check_call", "check_output"}


def _shell_uses(tree: ast.AST) -> list[int]:
    """Lines that run a program through a shell or hand subprocess a command string."""
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value.id if isinstance(node.func.value, ast.Name) else None
        if (owner, node.func.attr) in _SHELL_FUNCTIONS:
            lines.append(node.lineno)
        elif owner == "subprocess" and node.func.attr in _SUBPROCESS_FUNCTIONS:
            shell = any(
                k.arg == "shell" and not (isinstance(k.value, ast.Constant) and k.value.value is False)
                for k in node.keywords
            )
            command_string = bool(node.args) and isinstance(node.args[0], (ast.JoinedStr, ast.Constant))
            if shell or command_string:
                lines.append(node.lineno)
    return lines


@pytest.mark.spec("20261222-231257-external-programs-run-with-argument-lists-never-through-a-shell")
@pytest.mark.code_smell
@pytest.mark.proves("never through a shell")
def test_external_programs_never_run_through_a_shell() -> None:
    offenders = [
        f"{path.relative_to(PROJECT_ROOT)}:{line}"
        for path in NOMARR_DIR.rglob("*.py")
        for line in _shell_uses(ast.parse(path.read_text(encoding="utf-8")))
    ]
    assert offenders == []
