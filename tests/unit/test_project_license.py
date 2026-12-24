"""Nomarr's declared licence is AGPL-3.0-or-later, and every place that states it agrees."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.spec("20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-")
@pytest.mark.proves("LICENSE holds the GNU AGPL v3 text and pyproject.toml declares AGPL-3.0-or-later")
@pytest.mark.unit
@pytest.mark.checkout_only
def test_license_file_package_metadata_and_notice_name_the_same_licence() -> None:
    """LICENSE, pyproject.toml and the readme have to name the same licence."""
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    licence_text = (_ROOT / "LICENSE").read_text(encoding="utf-8")
    notice = (_ROOT / "NOTICE").read_text(encoding="utf-8")

    assert project["license"] == {"text": "AGPL-3.0-or-later"}
    assert (
        "License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)" in project["classifiers"]
    )
    assert licence_text.split("\n", 2)[:2] == [
        "                    GNU AFFERO GENERAL PUBLIC LICENSE",
        "                       Version 3, 19 November 2007",
    ]
    assert "13. Remote Network Interaction; Use with the GNU General Public License." in licence_text
    assert "(AGPL-3.0-or-later). See LICENSE." in notice.split("=" * 80, 1)[0]
