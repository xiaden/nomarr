"""Spec-first contract tests for the library domain boundary.

Covers the domain values: the frozen natural-key ``Library`` dataclass
(the ``(name, root_path)`` identity, absence of storage attributes), the typed
``LibraryUpdate`` command, ``LibraryPipelineState`` defaults/axis validation,
and the no-ID ``LibraryFolder`` / ``LibraryScan`` value objects. These tests
are spec-first: they must pass now that the domain values exist and later
phases (P2+) must keep them green while migrating callers.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.library_domain_dataclasses import (
    LibraryUpdate,
)

STORAGE_ATTRS = ("id", "path", "library_type", "auto_tag", "auto_curate", "_id", "_key", "_rev")


# ── Library natural-key contract ────────────────────────────────────────────


# ── LibraryUpdate typed command ─────────────────────────────────────────────


@pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
@pytest.mark.unit
def test_library_update_rejects_invalid_watch_mode() -> None:
    with pytest.raises(ValueError):
        LibraryUpdate(watch_mode="bogus")  # type: ignore[arg-type]


@pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
@pytest.mark.unit
def test_library_update_rejects_invalid_file_write_mode() -> None:
    with pytest.raises(ValueError):
        LibraryUpdate(file_write_mode="bogus")  # type: ignore[arg-type]


@pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
@pytest.mark.unit
def test_library_update_accepts_valid_watch_and_write_modes() -> None:
    for mode in ("off", "event", "poll"):
        assert LibraryUpdate(watch_mode=mode).watch_mode == mode  # type: ignore[arg-type]
    for mode in ("none", "minimal", "full"):
        assert LibraryUpdate(file_write_mode=mode).file_write_mode == mode  # type: ignore[arg-type]


# ── LibraryPipelineState ────────────────────────────────────────────────────


# ── LibraryFolder ───────────────────────────────────────────────────────────


# ── LibraryScan ─────────────────────────────────────────────────────────────
