"""Tests for library path reconciliation."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.reconcile_paths_comp import reconcile_library_paths
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_dataclass import Song


def _song(path: str) -> Song:
    """Build the domain ``Song`` a keyset page returns."""
    return Song(
        path=path,
        normalized_path=path.lstrip("/"),
        file_size=0,
        modified_time=0,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _serve_pages(db: MagicMock, rows: list[Song], cursors: list[str | None] | None = None) -> None:
    """Make ``db.library`` page *rows* (mutable, may shrink while paging) by normalized path."""

    def page(_library: Library, *, after_normalized_path: str | None, limit: int) -> list[Song]:
        if cursors is not None:
            cursors.append(after_normalized_path)
        ordered = sorted(rows, key=lambda song: song.normalized_path)
        return [s for s in ordered if after_normalized_path is None or s.normalized_path > after_normalized_path][
            :limit
        ]

    db.library.list_songs_after_normalized_path.side_effect = page


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.unit
@pytest.mark.proves(
    "paths read back from the database, which are checked again against the current root because a root can change after a row was stored"
)
def test_delete_policy_deletes_only_config_semantic_invalid_rows() -> None:
    """Rows shifted into a page by deletion must still be reconciled."""
    db = MagicMock()
    library = Library(name="Test Library", root_path="/music")
    rows = [_song("/invalid/one"), _song("/invalid/two"), _song("/valid")]
    cursors: list[str | None] = []
    _serve_pages(db, rows, cursors)

    def remove_song(path: str, _library: Library) -> None:
        rows[:] = [row for row in rows if row.path != path]

    db.library.remove_song_by_path.side_effect = remove_song

    def build_path(*, stored_path: str, **_kwargs: object) -> SimpleNamespace:
        if stored_path.startswith("/invalid"):
            return SimpleNamespace(
                status="invalid_config", reason="invalid config", fs_fact=None, is_valid=lambda: False
            )
        return SimpleNamespace(status="valid", reason=None, fs_fact=None, is_valid=lambda: True)

    with patch(
        "nomarr.components.library.reconcile_paths_comp.build_library_path_from_db",
        side_effect=build_path,
    ):
        result = reconcile_library_paths(db, library=library, policy="delete_invalid", batch_size=2)

    assert result["total_files"] == 3
    assert result["invalid_config"] == 2
    assert result["deleted_files"] == 2
    assert result["valid_files"] == 1
    assert cursors == [None, "invalid/two", "valid"]
    assert [row.path for row in rows] == ["/valid"]


@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize(
    "library_path",
    [
        *[
            SimpleNamespace(
                status="unknown",
                reason=kind,
                fs_fact=SimpleNamespace(kind=kind, presence="unknown"),
                is_valid=lambda: False,
            )
            for kind in (
                "resource_missing",
                "unconfirmed_missing",
                "permission_denied",
                "storage_unavailable",
                "transient_io",
                "storage_full",
                "read_only_fs",
                "invalid_path",
                "wrong_resource_type",
                "unknown",
            )
        ],
        SimpleNamespace(
            status="unknown",
            reason="absent",
            fs_fact=SimpleNamespace(kind="resource_missing", presence="absent"),
            is_valid=lambda: False,
        ),
        SimpleNamespace(
            status="invalid_config",
            reason="not a supported audio file format",
            fs_fact=SimpleNamespace(kind="resource_missing", presence="absent"),
            is_valid=lambda: False,
        ),
        SimpleNamespace(
            status="invalid_config",
            reason="path no longer within library root",
            fs_fact=SimpleNamespace(kind=None, presence="present"),
            is_valid=lambda: False,
        ),
        SimpleNamespace(
            status="valid", reason=None, fs_fact=SimpleNamespace(kind=None, presence="present"), is_valid=lambda: True
        ),
    ],
)
@pytest.mark.proves("Every other operation keeps the record when a file is missing or the result is inconclusive.")
def test_delete_invalid_refuses_every_filesystem_derived_or_inconclusive_fact(library_path: SimpleNamespace) -> None:
    """Filesystem facts and legacy not-found statuses never authorize deletion.

    The destructive gate is the conjunction ``status == "invalid_config"`` **and**
    ``fs_fact is None``: a config/semantic classification that carries any filesystem
    fact (a probe or an error, absent or present) must be preserved too.
    """
    db = MagicMock()
    library = Library(name="Test Library", root_path="/music")
    row = _song("/candidate")
    rows = [row]
    _serve_pages(db, rows)
    db.library.remove_song_by_path.side_effect = AssertionError("must not delete")

    with patch("nomarr.components.library.reconcile_paths_comp.build_library_path_from_db", return_value=library_path):
        result = reconcile_library_paths(db, library=library, policy="delete_invalid", batch_size=2)

    assert result["deleted_files"] == 0
    db.library.remove_song_by_path.assert_not_called()
    assert rows == [row]
    key = (
        "invalid_config"
        if library_path.status == "invalid_config"
        else "valid_files"
        if library_path.is_valid()
        else "unknown_status"
    )
    assert result[key] == 1


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.proves("Every other operation keeps the record when a file is missing")
def test_mark_invalid_never_deletes_invalid_rows() -> None:
    """``mark_invalid`` reports invalid paths without ever deleting them.

    Regardless of the invalid status, the report-only policy never reaches
    ``remove_song_by_path``, and the rows and class counters are preserved.
    """
    db = MagicMock()
    library = Library(name="Test Library", root_path="/music")
    rows = [_song("/invalid/config"), _song("/missing/file")]
    _serve_pages(db, rows)
    db.library.remove_song_by_path.side_effect = AssertionError("must not delete")

    def build_path(*, stored_path: str, **_kwargs: object) -> SimpleNamespace:
        if stored_path == "/invalid/config":
            return SimpleNamespace(
                status="invalid_config", reason="invalid config", fs_fact=None, is_valid=lambda: False
            )
        return SimpleNamespace(
            status="unknown",
            reason="file missing",
            fs_fact=SimpleNamespace(kind="resource_missing", presence="absent"),
            is_valid=lambda: False,
        )

    with patch(
        "nomarr.components.library.reconcile_paths_comp.build_library_path_from_db",
        side_effect=build_path,
    ):
        result = reconcile_library_paths(db, library=library, policy="mark_invalid", batch_size=2)

    assert result["deleted_files"] == 0
    assert result["invalid_config"] == 1
    assert result["unknown_status"] == 1
    assert [row.path for row in rows] == ["/invalid/config", "/missing/file"]
    db.library.remove_song_by_path.assert_not_called()


@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.proves("Every other operation keeps the record when a file is missing or the result is inconclusive.")
def test_disabled_library_rows_survive_delete_invalid() -> None:
    """A disabled library reads as invalid config for every path; no scan proved any file absent."""
    db = MagicMock()
    library = Library(name="Test Library", root_path="/music", is_enabled=False)
    rows = [_song("/music/a.flac"), _song("/music/b.flac")]
    _serve_pages(db, rows)
    db.library.remove_song_by_path.side_effect = AssertionError("must not delete")
    disabled = SimpleNamespace(
        status="invalid_config", reason="Library is disabled", fs_fact=None, is_valid=lambda: False
    )

    with patch("nomarr.components.library.reconcile_paths_comp.build_library_path_from_db", return_value=disabled):
        result = reconcile_library_paths(db, library=library, policy="delete_invalid", batch_size=1)

    assert result["total_files"] == 2
    assert result["invalid_config"] == 2
    assert result["deleted_files"] == 0
    assert len(rows) == 2
