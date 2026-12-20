"""Unit tests for ``write_file_tags_wf`` — filtering, resolution, and the workflow."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.external_change_comp import EXTERNAL_CHANGES
from nomarr.components.tagging.safe_write_comp import SafeWriteResult
from nomarr.components.tagging.tag_write_plan_comp import filter_tags_for_mode as _filter_tags_for_mode
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.fs_contract import FsFact
from nomarr.workflows.processing.write_file_tags_wf import (
    WriteResult,
    _release_failed_write,
    _resolve_library_path,
    write_file_tags_workflow,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.helpers.dto.library_dto import WriteOutcome

_MODULE = "nomarr.workflows.processing.write_file_tags_wf"
TEST_LIBRARY_UUID = "00000000-0000-0000-0000-000000000001"


@pytest.mark.unit
class TestFilterTagsForMode:
    """Tests for ``_filter_tags_for_mode`` mode filtering logic."""

    @staticmethod
    def _make_tags(*keys: str) -> Tags:
        """Build a Tags DTO from tag key strings."""
        return Tags(items=tuple(Tag(name=k, values=("v",)) for k in keys))

    def test_none_mode_returns_none(self) -> None:
        """target_mode='none' always returns None (clear the namespace)."""
        tags = self._make_tags("mood-strict", "genre", "tempo")
        result = _filter_tags_for_mode(tags, "none", has_calibration=True)
        assert result is None

    def test_full_mode_with_calibration_returns_all_tags(self) -> None:
        """target_mode='full' + has_calibration returns all tags."""
        tags = self._make_tags("mood-strict", "genre", "tempo")
        result = _filter_tags_for_mode(tags, "full", has_calibration=True)
        assert len(result.items) == 3
        keys = {t.name for t in result.items}
        assert keys == {"mood-strict", "genre", "tempo"}

    def test_full_mode_without_calibration_filters_mood_tags(self) -> None:
        """target_mode='full' + no calibration filters out mood-prefixed tags."""
        tags = self._make_tags("mood-strict", "genre", "tempo", "mood-loose")
        result = _filter_tags_for_mode(tags, "full", has_calibration=False)
        assert len(result.items) == 2
        keys = {t.name for t in result.items}
        assert keys == {"genre", "tempo"}

    def test_minimal_mode_with_calibration_returns_only_mood_tags(self) -> None:
        """target_mode='minimal' + has_calibration returns only mood-prefixed tags."""
        tags = self._make_tags("mood-strict", "mood-regular", "genre", "tempo")
        result = _filter_tags_for_mode(tags, "minimal", has_calibration=True)
        assert len(result.items) == 2
        keys = {t.name for t in result.items}
        assert keys == {"mood-strict", "mood-regular"}

    def test_minimal_mode_without_calibration_returns_none(self) -> None:
        """target_mode='minimal' + no calibration: mood tags filtered, then mood filter finds nothing -> None."""
        tags = self._make_tags("mood-strict", "mood-regular", "genre")
        result = _filter_tags_for_mode(tags, "minimal", has_calibration=False)
        assert result is None

    def test_minimal_mode_ignores_non_mood_tags_even_with_calibration(self) -> None:
        """Only mood-prefixed tags pass minimal mode, regardless of calibration."""
        tags = self._make_tags("mood-strict", "nom-valence", "effnet_genre")
        result = _filter_tags_for_mode(tags, "minimal", has_calibration=True)
        keys = {t.name for t in result.items}
        assert keys == {"mood-strict"}

    def test_none_input_tags_returns_none(self) -> None:
        """None input Tags yield None (clear) in all modes."""
        tags: Tags | None = None
        for mode in ("none", "minimal", "full"):
            for calib in (True, False):
                result = _filter_tags_for_mode(tags, mode, has_calibration=calib)
                assert result is None


@pytest.mark.unit
class TestFailedWriteCleanup:
    """Failed writes release claims without clearing pending state."""

    def test_release_failed_write_only_releases_claim(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A failed write remains eligible for reconciliation retry."""
        calls: list[tuple[object, SongIdentity, str]] = []

        def record_release(db: object, file_key: SongIdentity, worker_id: str) -> None:
            calls.append((db, file_key, worker_id))

        monkeypatch.setattr(
            "nomarr.workflows.processing.write_file_tags_wf.release_claim",
            record_release,
        )

        db = object()
        identity = SongIdentity(
            library=LibraryIdentity(library_uuid=TEST_LIBRARY_UUID),
            normalized_path="song.mp3",
        )
        _release_failed_write(db, identity, "reconcile:1")

        assert calls == [(db, identity, "reconcile:1")]


def _identity(normalized_path: str = "song.mp3") -> SongIdentity:
    """Build the semantic locator shared by the workflow fixtures."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid=TEST_LIBRARY_UUID, name="lib1", root_path="/music"),
        normalized_path=normalized_path,
    )


def _song(
    *,
    path: str = "/music/song.mp3",
    normalized_path: str = "song.mp3",
    modified_time: int = 1000,
    chromaprint: str | None = None,
) -> Song:
    """Build a semantic ``Song`` for path-resolution and workflow tests."""
    return Song(
        path=path,
        normalized_path=normalized_path,
        file_size=100,
        modified_time=modified_time,
        duration_seconds=None,
        chromaprint=chromaprint,
        needs_tagging=False,
        is_valid=True,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1000,
    )


def _library() -> Library:
    """Build the domain ``Library`` owning ``/music``."""
    return Library(name="lib1", root_path="/music", library_uuid=TEST_LIBRARY_UUID)


@pytest.fixture(autouse=True)
def _no_remembered_verdicts() -> Iterator[None]:
    """Fingerprint verdicts are process-wide; each test starts and ends with none."""
    EXTERNAL_CHANGES.clear()
    yield
    EXTERNAL_CHANGES.clear()


def _library_path() -> LibraryPath:
    """Build a validated ``LibraryPath`` for ``song.mp3``."""
    return LibraryPath(
        relative="song.mp3",
        absolute=Path("/music/song.mp3"),
        library_id="lib1",
        status="valid",
    )


@pytest.fixture
def workflow(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Wire the workflow module with typed recorders and a fake ``TagWriter``."""
    db = MagicMock()
    release_calls: list[tuple[object, SongIdentity, str]] = []
    written_calls: list[tuple[object, SongIdentity, str]] = []

    def record_release(database: object, file_key: SongIdentity, worker_id: str) -> None:
        release_calls.append((database, file_key, worker_id))

    def record_set_written(database: object, file_key: SongIdentity, worker_id: str) -> None:
        written_calls.append((database, file_key, worker_id))

    monkeypatch.setattr(f"{_MODULE}.release_claim", record_release)
    monkeypatch.setattr(f"{_MODULE}.set_file_written", record_set_written)
    monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: _library())
    monkeypatch.setattr(f"{_MODULE}.build_library_path_from_db", lambda **_kwargs: _library_path())
    monkeypatch.setattr(f"{_MODULE}.resolve_library_root", lambda _db, _lib: Path("/music"))

    writer_cls = MagicMock()
    writer_cls.return_value.write_safe.return_value = SafeWriteResult(success=True, new_mtime_ms=4242)
    monkeypatch.setattr(f"{_MODULE}.TagWriter", writer_cls)

    db.library.list_tags_for_song.return_value = ()
    return SimpleNamespace(
        db=db,
        identity=_identity(),
        release_calls=release_calls,
        written_calls=written_calls,
        writer_cls=writer_cls,
    )


@pytest.mark.unit
class TestResolveLibraryPath:
    """Direct coverage for ``_resolve_library_path`` library/path resolution."""

    def test_empty_stored_path_returns_none_none(self) -> None:
        """A song carrying no physical path cannot resolve a library."""
        assert _resolve_library_path(_song(path=""), MagicMock()) == (None, None)

    def test_unknown_library_returns_none_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No containing library is a clean ``(None, None)`` miss."""
        monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: None)
        assert _resolve_library_path(_song(), MagicMock()) == (None, None)

    def test_invalid_library_path_returns_none_and_library(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A known library with an invalid path returns the library for diagnosis."""
        library = _library()
        invalid = LibraryPath(
            relative="song.mp3",
            absolute=Path("/music/song.mp3"),
            library_id="lib1",
            status="not_found",
            reason="gone",
        )
        monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: library)
        monkeypatch.setattr(f"{_MODULE}.build_library_path_from_db", lambda **_kwargs: invalid)
        assert _resolve_library_path(_song(), MagicMock()) == (None, library)

    def test_valid_path_returns_path_and_library(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A valid path returns the ``LibraryPath`` and its library, keyed by name."""
        library = _library()
        path = _library_path()
        captured: dict[str, object] = {}

        def fake_build(**kwargs: object) -> LibraryPath:
            captured.update(kwargs)
            return path

        monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: library)
        monkeypatch.setattr(f"{_MODULE}.build_library_path_from_db", fake_build)
        assert _resolve_library_path(_song(), MagicMock()) == (path, library)
        assert captured["library_id"] == library.name
        assert "check_disk" not in captured

    def test_resolution_uses_real_build_library_path_without_disk_check(self, tmp_path: Path) -> None:
        """Real resolution chain (only the DB facade mocked) must stay disk-probe-free.

        Drives real ``_resolve_library_path`` -> real ``find_library_containing_path`` ->
        real ``build_library_path_from_db``. A missing config-resolvable file can only come
        back ``valid`` if ``check_disk`` was removed in place.
        """
        library = Library(name="lib1", root_path=str(tmp_path), library_uuid="uuid-lib1")
        db = MagicMock()
        db.library.list_libraries.return_value = [library]
        # The builder's library_id branch re-fetches the named library, so the
        # facade lookup must return the same domain library as list_libraries.
        db.library.get_library_by_name.return_value = library
        song = _song(path=str(tmp_path / "gone.mp3"), normalized_path="gone.mp3")

        library_path, resolved_library = _resolve_library_path(song, db)

        assert resolved_library is not None
        assert library_path is not None
        assert library_path.status == "valid"


@pytest.mark.unit
class TestWriteFileTagsWorkflow:
    """Direct coverage for the migrated ``write_file_tags_workflow``."""

    @staticmethod
    def _run(workflow: SimpleNamespace, *, mode: str = "full", calibration: bool = True):
        return write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode=mode,
            has_calibration=calibration,
        )

    def test_scanning_conflict_is_raised_before_physical_writer(self, workflow: SimpleNamespace) -> None:
        """The real workflow guard prevents TagWriter mutation during scanning."""
        conflict = LibraryOperationConflict("physical_write", scan_state="scanning", tag_write_state="not_written")
        workflow.db.library.regions = MagicMock(spec=["assert_physical_write_allowed"])
        workflow.db.library.regions.assert_physical_write_allowed.side_effect = conflict

        with pytest.raises(LibraryOperationConflict):
            self._run(workflow)

        workflow.writer_cls.return_value.write_safe.assert_not_called()
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    def test_missing_locator_releases_claim_and_reports_song_record_missing(self, workflow: SimpleNamespace) -> None:
        """A stale/missing locator is a clean domain miss that releases the exact claim."""
        workflow.db.library.get_song.return_value = None
        result = self._run(workflow)
        assert result.file_key is workflow.identity
        assert result.success is False
        assert result.outcome == "song_record_missing"
        assert result.fs_fact is None
        assert workflow.identity.normalized_path not in (result.error or "")
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]
        assert workflow.written_calls == []

    def test_invalid_path_releases_claim(self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
        """No containing library releases the claim and reports the domain-miss outcome."""
        workflow.db.library.get_song.return_value = _song()
        monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: None)
        result = self._run(workflow)
        assert result.outcome == "library_unresolved"
        assert result.fs_fact is None
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    def test_structurally_invalid_path_reports_invalid_path_fact(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A known library with an invalid path reports the invalid_path fact."""
        workflow.db.library.get_song.return_value = _song()
        invalid = LibraryPath(
            relative="song.mp3",
            absolute=Path("/music/song.mp3"),
            library_id="lib1",
            status="invalid_config",
            reason="not relative to root",
        )
        monkeypatch.setattr(f"{_MODULE}.build_library_path_from_db", lambda **_kwargs: invalid)
        result = self._run(workflow)
        assert result.outcome is None
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "invalid_path"
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    def test_missing_library_root_releases_claim(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A known library whose root does not resolve fails without writing."""
        workflow.db.library.get_song.return_value = _song()
        monkeypatch.setattr(f"{_MODULE}.resolve_library_root", lambda _db, _lib: None)
        result = self._run(workflow)
        assert result.outcome == "library_unresolved"
        assert result.fs_fact is None
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    def test_list_tags_projects_only_nom_namespace(self, workflow: SimpleNamespace) -> None:
        """Only ``nom`` assignments cross into the writer's ``Tags`` DTO."""
        workflow.db.library.get_song.return_value = _song(modified_time=555)
        workflow.db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="genre", value="rock", namespace="nom"),
            SongTagAssignment(name="other", value="hidden", namespace="default"),
            SongTagAssignment(name="mood-strict", value="happy", namespace="nom"),
        )
        result = self._run(workflow, mode="full", calibration=True)
        workflow.writer_cls.assert_called_once_with(overwrite=True, namespace="nom")
        args = workflow.writer_cls.return_value.write_safe.call_args.args
        assert args[3] == 555
        tags = args[1]
        assert isinstance(tags, Tags)
        assert {tag.name: tag.values for tag in tags.items} == {"genre": ("rock",), "mood-strict": ("happy",)}
        assert result.tags_written == 2

    def test_success_sets_modified_time_and_file_written_with_identity(self, workflow: SimpleNamespace) -> None:
        """A successful write syncs mtime and advances state with the ``SongIdentity``."""
        workflow.db.library.get_song.return_value = _song()
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(success=True, new_mtime_ms=4242)
        workflow.db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="genre", value="rock", namespace="nom"),
        )
        result = self._run(workflow)
        assert result.success is True
        assert result.file_key is workflow.identity
        assert result.tags_written == 1
        workflow.db.library.set_modified_time.assert_called_once_with(workflow.identity, 4242)
        assert workflow.written_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]
        assert workflow.release_calls == []

    def test_success_without_new_mtime_skips_modified_time(self, workflow: SimpleNamespace) -> None:
        """A writer that reports no new mtime does not touch the scalar intent."""
        workflow.db.library.get_song.return_value = _song()
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(success=True, new_mtime_ms=None)
        result = self._run(workflow)
        assert result.success is True
        workflow.db.library.set_modified_time.assert_not_called()
        assert workflow.written_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    @pytest.mark.parametrize(
        ("outcome", "fact"),
        [
            ("modified_externally", None),
            ("audio_sanity_failed", None),
            ("probe_failed_transient", None),
            ("probe_unsupported", None),
            ("write_failed", None),
            ("write_failed", FsFact(presence="unknown", kind="transient_io", errno=5)),
        ],
        ids=[
            "modified-externally",
            "audio-sanity-failed",
            "probe-failed-transient",
            "probe-unsupported",
            "write-failed",
            "write-failed-with-fact",
        ],
    )
    def test_safe_write_failure_passes_through_producer_result(
        self,
        workflow: SimpleNamespace,
        outcome: WriteOutcome,
        fact: FsFact | None,
    ) -> None:
        """A safe-write failure releases the claim and passes the producer's structured result through."""
        workflow.db.library.get_song.return_value = _song()
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False,
            outcome=outcome,
            fs_fact=fact,
        )
        result = self._run(workflow)
        assert result.success is False
        assert result.outcome == outcome
        assert result.fs_fact is fact
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]
        assert workflow.written_calls == []

    def test_modified_externally_preserves_outcome_and_legacy_token(self, workflow: SimpleNamespace) -> None:
        """External modification keeps its structured outcome and the derived legacy token."""
        workflow.db.library.get_song.return_value = _song()
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False,
            outcome="modified_externally",
        )
        result = self._run(workflow)
        assert result.outcome == "modified_externally"
        assert result.error == "file_modified_externally"
        assert result.fs_fact is None
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    def test_missing_persisted_fingerprint_still_attempts_exactly_once(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflow.db.library.get_song.return_value = _song(chromaprint=None)
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        calls: list[object] = []
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda path: calls.append(path) or "fingerprint",
            raising=False,
        )
        result = self._run(workflow)
        assert result.evidence_class == "fingerprint_indeterminate"
        assert calls == [_library_path()]

    def test_same_fingerprint_none_performs_no_recovery_mutation(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflow.db.library.get_song.return_value = _song(chromaprint="fingerprint")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda _path: "fingerprint",
            raising=False,
        )
        result = write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            requested_mode="none",
        )
        assert result.success is False
        assert result.evidence_class == "fingerprint_same"
        assert result.terminal_outcome == "pending"
        assert workflow.db.library.refresh_hydrated_song.call_count == 0
        assert workflow.writer_cls.return_value.write_safe.call_count == 1

    def test_same_fingerprint_database_refresh_commits_before_success(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflow.db.library.get_song.return_value = _song(chromaprint="fingerprint")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda _path: "fingerprint",
            raising=False,
        )
        monkeypatch.setattr(f"{_MODULE}._refresh_input", lambda _path: object())
        monkeypatch.setattr("os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_size=100))
        workflow.db.library.refresh_hydrated_song.return_value = None
        result = write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            requested_mode="database",
        )
        assert result.success is True
        assert result.terminal_outcome == "refreshed"
        workflow.db.library.refresh_hydrated_song.assert_called_once()
        workflow.writer_cls.return_value.write_safe.assert_called_once()

    def test_an_unchanged_external_change_is_not_fingerprinted_again(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Spec: a file another app changed (Lidarr retagging, 2026-12-19) waits on a decision
        # without being decoded again every write run; it is decoded again only once the file
        # changes, and it counts as waiting until it is written.
        workflow.db.library.get_song.return_value = _song(chromaprint="fingerprint")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        decodes: list[object] = []
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda path: decodes.append(path) or "fingerprint",
            raising=False,
        )
        file = SimpleNamespace(st_mtime=2.0, st_size=100)
        monkeypatch.setattr("os.stat", lambda _path, **_kwargs: file)

        def run() -> object:
            return write_file_tags_workflow(
                workflow.db,
                workflow.identity,
                worker_id="reconcile:uuid-lib1",
                target_mode="full",
                has_calibration=True,
                requested_mode="none",
            )

        first, second = run(), run()
        assert [first.evidence_class, second.evidence_class] == ["fingerprint_same", "fingerprint_same"]
        assert len(decodes) == 1
        assert EXTERNAL_CHANGES.count() == 1

        file.st_mtime = 3.0  # changed again
        run()
        assert len(decodes) == 2

    def test_writing_an_external_change_stops_counting_it(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Spec: once Nomarr's tags are written over the changed file ("files"), it no longer
        # counts as waiting on a decision.
        workflow.db.library.get_song.return_value = _song(chromaprint="fingerprint")
        workflow.writer_cls.return_value.write_safe.side_effect = [
            SafeWriteResult(success=False, outcome="modified_externally"),
            SafeWriteResult(success=True, new_mtime_ms=3000),
        ]
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda _path: "fingerprint",
            raising=False,
        )
        monkeypatch.setattr("os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_size=100))
        result = write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            requested_mode="files",
        )
        assert result.success is True
        assert EXTERNAL_CHANGES.count() == 0

    def test_different_fingerprint_requires_successful_replacement(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflow.db.library.get_song.return_value = _song(chromaprint="old")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda _path: "new",
            raising=False,
        )
        monkeypatch.setattr("os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_size=100))
        workflow.db.library.replace_song_for_reimport.side_effect = RuntimeError("replacement failed")
        monkeypatch.setattr(
            f"{_MODULE}._replacement_input",
            lambda _song, _path: object(),
        )
        result = write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            requested_mode="none",
        )
        assert result.success is False
        assert result.terminal_outcome == "failed"
        workflow.db.library.replace_song_for_reimport.assert_called_once()

    def test_unexpected_exception_is_redacted(self, workflow: SimpleNamespace) -> None:
        """An unexpected failure stays generic and leaks no path or locator detail."""
        workflow.db.library.get_song.side_effect = RuntimeError("secret internal /music/song.mp3")
        result = self._run(workflow)
        error = result.error or ""
        assert result.success is False
        assert result.outcome == "write_failed"
        assert result.fs_fact is None
        assert "secret" not in error
        assert "/music" not in error
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]


@pytest.mark.unit
class TestWriteResultErrorFallback:
    """The derived ``error`` falls back to ``fs_fact.kind`` only when ``outcome`` is absent."""

    def test_fs_fact_kind_used_when_outcome_is_none(self) -> None:
        """With no outcome, the structured fact kind is the error text."""
        result = WriteResult(
            file_key=_identity(),
            tags_written=0,
            tags_filtered=0,
            success=False,
            fs_fact=FsFact(presence="unknown", kind="invalid_path", errno=None),
        )
        assert result.outcome is None
        assert result.error == "invalid_path"

    def test_no_truth_channel_returns_none(self) -> None:
        """A failure carrying neither outcome nor fact derives no error text."""
        result = WriteResult(
            file_key=_identity(),
            tags_written=0,
            tags_filtered=0,
            success=False,
            outcome=None,
            fs_fact=None,
        )
        assert result.error is None

    def test_structured_outcome_wins_over_fs_fact(self) -> None:
        """When both channels are present, the structured outcome is authoritative."""
        result = WriteResult(
            file_key=_identity(),
            tags_written=0,
            tags_filtered=0,
            success=False,
            outcome="song_record_missing",
            fs_fact=FsFact(presence="unknown", kind="permission_denied", errno=13),
        )
        assert result.error == "song_record_missing"


@pytest.mark.unit
class TestStagedReplacement:
    """Run-local replacement staging keeps replacement out of physical success."""

    def test_different_fingerprint_with_stage_defers_replacement(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A staged different-content recovery records replacement without applying it."""
        workflow.db.library.get_song.return_value = _song(chromaprint="old")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        replacement_input = object()
        stage: list[tuple[SongIdentity, object]] = []
        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            lambda _path: "new",
            raising=False,
        )
        monkeypatch.setattr(f"{_MODULE}._replacement_input", lambda _song, _path: replacement_input)

        result = write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            replacement_stage=stage,
        )

        assert result.success is True
        assert result.terminal_outcome == "replaced"
        assert result.tags_written == 0
        assert result.replacement_input == (workflow.identity, replacement_input)
        assert stage == [(workflow.identity, replacement_input)]
        workflow.db.library.replace_song_for_reimport.assert_not_called()
        assert workflow.writer_cls.return_value.write_safe.call_count == 1
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]
        assert workflow.written_calls == []
