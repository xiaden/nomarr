"""Spec: the research runners take their data root from config, not from paths baked into the code.

"""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "research_paths", REPO / "scripts/segmentation_research/research_paths.py"
)
assert _spec is not None and _spec.loader is not None
research_paths = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(research_paths)


def _scripts_dir(tmp_path: Path) -> Path:
    here = tmp_path / "scripts" / "segmentation_research"
    here.mkdir(parents=True)
    (here / "research_paths.toml").write_text('root = "research-data"\n')
    return here


@pytest.mark.unit
def test_default_config_is_relative_to_repo(tmp_path: Path) -> None:
    # Spec: with no local config, the committed default root is used, read from the repository root.
    here = _scripts_dir(tmp_path)
    assert research_paths.research_root(here) == tmp_path / "research-data"


@pytest.mark.unit
def test_local_config_wins(tmp_path: Path) -> None:
    # Spec: research_paths.local.toml, when present, overrides the default.
    here = _scripts_dir(tmp_path)
    (here / "research_paths.local.toml").write_text('root = "/data/research"\n')
    assert research_paths.research_root(here) == Path("/data/research")


@pytest.mark.unit
def test_local_config_is_gitignored() -> None:
    # Spec: the local config is the user's own and never committed.
    local = "scripts/segmentation_research/research_paths.local.toml"
    result = subprocess.run(["git", "check-ignore", "-q", local], cwd=REPO, check=False)
    assert result.returncode == 0


@pytest.mark.unit
def test_no_machine_paths_in_research_scripts() -> None:
    # Spec: no research script names a path on this machine's data disks.
    for script in (REPO / "scripts/segmentation_research").glob("*.py"):
        text = script.read_text()
        assert "/raid/" not in text and "/nas/" not in text, script.name
