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
from nomarr.helpers.dataclasses.tags_dataclass import Tags
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.fs_contract import FsFact
from nomarr.helpers.tag_key_mapping import FileTagNames
from nomarr.workflows.processing.write_file_tags_wf import (
    write_file_tags_workflow,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.helpers.dto.library_dto import WriteOutcome

_MODULE = "nomarr.workflows.processing.write_file_tags_wf"
TEST_LIBRARY_UUID = "00000000-0000-0000-0000-000000000001"


_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_SPEC = "20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e"


@pytest.mark.unit
class TestFilterTagsForMode:
    """What each write mode puts in a file, decided on the stored (prefixed) names."""

    @staticmethod
    def _assignments() -> list[SongTagAssignment]:
        return [
            SongTagAssignment(name="nom:mood-strict", value="happy", namespace="nom"),
            SongTagAssignment(name="nom:mood-loose", value="calm", namespace="nom"),
            SongTagAssignment(name=_HAPPY, value="0.83", namespace="nom"),
            SongTagAssignment(name="nom:source", value="flac", namespace="nom"),
        ]

    @staticmethod
    def _names(tags: Tags | None) -> set[str]:
        return {tag.name for tag in tags.items} if tags is not None else set()

    @pytest.mark.spec(_SPEC)
    @pytest.mark.proves("`none` removes the Nomarr namespace")
    def test_none_mode_returns_none(self) -> None:
        assert _filter_tags_for_mode(self._assignments(), FileTagNames(), "none", has_calibration=True) is None

    @pytest.mark.spec(_SPEC)
    @pytest.mark.proves("`full` writes all available Nomarr tags")
    def test_full_mode_with_calibration_writes_everything_with_the_score_under_its_label(self) -> None:
        result = _filter_tags_for_mode(self._assignments(), FileTagNames(), "full", has_calibration=True)
        assert self._names(result) == {"nom:mood-strict", "nom:mood-loose", "nom:happy", "nom:source"}

    @pytest.mark.spec(_SPEC)
    @pytest.mark.proves("Without calibration, mood-tier tags and head scores are omitted")
    def test_full_mode_without_calibration_drops_mood_tiers_and_head_scores(self) -> None:
        result = _filter_tags_for_mode(self._assignments(), FileTagNames(), "full", has_calibration=False)
        assert self._names(result) == {"nom:source"}

    @pytest.mark.spec(_SPEC)
    @pytest.mark.proves("`minimal` writes only calibrated mood-tier tags")
    def test_minimal_mode_with_calibration_writes_only_the_mood_tiers(self) -> None:
        result = _filter_tags_for_mode(self._assignments(), FileTagNames(), "minimal", has_calibration=True)
        assert self._names(result) == {"nom:mood-strict", "nom:mood-loose"}

    @pytest.mark.spec(_SPEC)
    @pytest.mark.proves("Without calibration, mood-tier tags and head scores are omitted")
    def test_minimal_mode_without_calibration_writes_nothing(self) -> None:
        assert _filter_tags_for_mode(self._assignments(), FileTagNames(), "minimal", has_calibration=False) is None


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

    def record_set_written(database: object, file_key: SongIdentity, worker_id: str, written: object = None) -> None:
        assert written is not None  # the writer always says which tag set the file now holds
        written_calls.append((database, file_key, worker_id))

    monkeypatch.setattr(f"{_MODULE}.release_claim", record_release)
    monkeypatch.setattr(f"{_MODULE}.set_file_written", record_set_written)
    monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: _library())
    monkeypatch.setattr(f"{_MODULE}.build_library_path_from_db", lambda **_kwargs: _library_path())
    monkeypatch.setattr(f"{_MODULE}.resolve_library_root", lambda _db, _lib: Path("/music"))

    monkeypatch.setattr(f"{_MODULE}.load_file_tag_names", lambda _db: FileTagNames())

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

    @pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves(
        "Scan, hydration, tag-write and destructive maintenance operations are admitted through one shared boundary"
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

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves(
        "failed writes release the claim, leave the file eligible for retry, and report failure without claiming reconciliation completed"
    )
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

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves(
        "failed writes release the claim, leave the file eligible for retry, and report failure without claiming reconciliation completed"
    )
    def test_invalid_path_releases_claim(self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
        """No containing library releases the claim and reports the domain-miss outcome."""
        workflow.db.library.get_song.return_value = _song()
        monkeypatch.setattr(f"{_MODULE}.find_library_containing_path", lambda _db, _path: None)
        result = self._run(workflow)
        assert result.outcome == "library_unresolved"
        assert result.fs_fact is None
        assert result.file_key is workflow.identity
        assert workflow.release_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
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

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves("failed writes release the claim, leave the file eligible for retry, and report failure")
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

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves("`full` writes all available Nomarr tags")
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

    @pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.spec("20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together")
    @pytest.mark.proves(
        "After a successful tag write the song row holds the rewritten file's modified time and its size"
    )
    def test_success_sets_modified_time_and_file_written_with_identity(self, workflow: SimpleNamespace) -> None:
        """A successful write syncs mtime and size and advances state with the ``SongIdentity``."""
        workflow.db.library.get_song.return_value = _song()
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=True, new_mtime_ms=4242, new_size=9001
        )
        workflow.db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="genre", value="rock", namespace="nom"),
        )
        result = self._run(workflow)
        assert result.success is True
        assert result.file_key is workflow.identity
        assert result.tags_written == 1
        workflow.db.library.set_modified_time.assert_called_once_with(workflow.identity, 4242, file_size=9001)
        assert workflow.written_calls == [(workflow.db, workflow.identity, "reconcile:uuid-lib1")]
        assert workflow.release_calls == []

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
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
    @pytest.mark.proves("failed writes release the claim, leave the file eligible for retry, and report failure")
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

    @pytest.mark.spec("20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-")
    @pytest.mark.proves("an absent or uncomputable fingerprint is indeterminate and stays pending")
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

    @pytest.mark.spec("20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-")
    @pytest.mark.proves("none leaves the file and Nomarr alone")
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

    @pytest.mark.spec("20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-")
    @pytest.mark.proves("reported as done only once they are saved.")
    def test_database_refresh_conflict_aborts_the_batch_instead_of_failing_the_file(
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
        monkeypatch.setattr(
            "os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)
        )
        workflow.db.library.refresh_hydrated_song.side_effect = LibraryOperationConflict(
            "physical_write", scan_state="scanning", tag_write_state="writing"
        )
        with pytest.raises(LibraryOperationConflict):
            write_file_tags_workflow(
                workflow.db,
                workflow.identity,
                worker_id="reconcile:uuid-lib1",
                target_mode="full",
                has_calibration=True,
                requested_mode="database",
            )

    @pytest.mark.spec("20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-")
    @pytest.mark.proves("reported as done only once they are saved")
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
        monkeypatch.setattr(
            "os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)
        )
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
        assert workflow.db.library.refresh_hydrated_song.call_args.args[2:] == (2000, 100)  # time and size
        workflow.writer_cls.return_value.write_safe.assert_called_once()

    @pytest.mark.spec("20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-")
    @pytest.mark.proves("an unchanged external change keeps its verdict and is not decoded again")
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
        file = SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)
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

    @pytest.mark.spec("20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura")
    @pytest.mark.proves("a successful write stops counting it")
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
        monkeypatch.setattr(
            "os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)
        )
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

    @pytest.mark.spec("20261224-111039-a-file-replaced-while-nomarr-compares-its-audio-is-not-overwritten")
    @pytest.mark.proves(
        "A file that is replaced while its audio fingerprint is being compared is refused as changed and not overwritten."
    )
    def test_files_mode_guard_uses_the_time_the_fingerprint_was_judged_against(
        self, workflow: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A file replaced while it is decoded must still be refused by the retry's guard.
        workflow.db.library.get_song.return_value = _song(chromaprint="fingerprint")
        workflow.writer_cls.return_value.write_safe.return_value = SafeWriteResult(
            success=False, outcome="modified_externally"
        )
        file = SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)

        def decode_while_replaced(_path):
            file.st_mtime, file.st_mtime_ns = 9.0, 9_000_000_000
            return "fingerprint"

        monkeypatch.setattr(
            "nomarr.components.library.metadata_extraction_comp.compute_chromaprint_for_file",
            decode_while_replaced,
            raising=False,
        )
        monkeypatch.setattr("os.stat", lambda _path, **_kwargs: file)
        write_file_tags_workflow(
            workflow.db,
            workflow.identity,
            worker_id="reconcile:uuid-lib1",
            target_mode="full",
            has_calibration=True,
            requested_mode="files",
        )
        retry = workflow.writer_cls.return_value.write_safe.call_args_list[-1]
        assert retry.args[3] == 2000

    @pytest.mark.spec("20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import")
    @pytest.mark.proves("failure of an immediate replacement is failed, not success")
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
        monkeypatch.setattr(
            "os.stat", lambda _path, **_kwargs: SimpleNamespace(st_mtime=2.0, st_mtime_ns=2_000_000_000, st_size=100)
        )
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

    @pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
    @pytest.mark.proves("the visible text never contains file paths")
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
class TestStagedReplacement:
    """Run-local replacement staging keeps replacement out of physical success."""

    @pytest.mark.spec("20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import")
    @pytest.mark.proves("staged and applied later when a stage is supplied")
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


@pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
@pytest.mark.proves("nothing from the file's Nomarr namespace")
def test_the_refresh_after_a_write_reads_back_only_source_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """The file just written carries the owner's tags; refreshing the database from it imports none of them."""
    from nomarr.workflows.processing.write_file_tags_wf import _refresh_input

    metadata = {"title": "Song", "isrc": "GBAAA0000001", "duration": 2.0}
    monkeypatch.setattr("nomarr.components.library.metadata_extraction_comp.extract_metadata", lambda _path: metadata)

    refreshed = _refresh_input(MagicMock())

    assert dict(refreshed.entity_tags) == {"title": ["Song"], "isrc": ["GBAAA0000001"]}
