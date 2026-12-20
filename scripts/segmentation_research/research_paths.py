"""Where the research runners read and write their data.

The root comes from ``research_paths.local.toml`` next to this file when it exists (your own
machine's paths; gitignored), else from the committed ``research_paths.toml``. A relative root
is read from the repository root. Layout under the root: ``cache/``, ``datasets/``, ``eval/``.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_CONFIG = HERE / "research_paths.toml"
LOCAL_CONFIG = HERE / "research_paths.local.toml"


def research_root(here: Path = HERE) -> Path:
    """The research data root: the local config's ``root`` if present, else the default's."""
    local, default = here / LOCAL_CONFIG.name, here / DEFAULT_CONFIG.name
    with (local if local.is_file() else default).open("rb") as fh:
        root = Path(tomllib.load(fh)["root"]).expanduser()
    return root if root.is_absolute() else here.parents[1] / root
