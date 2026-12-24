"""Regression coverage for the sealed song-tag facade.

Proves replace/add/remove idempotence, duplicate-safe relink and orphan/provenance
cleanup, numeric/tag searches returning domain values, and batched statistics —
all expressed against the ``TagRef``/``SongIdentity``/``SongTagAssignment``
domain surface of ``LibraryTagsDb`` (no raw rows, no integer tag ids, no
deleted legacy method names).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    RelinkResult,
    SongTagAssignment,
    TagCleanupResult,
    TagRef,
    TagUsage,
)
from nomarr.persistence.api.library_tags import LibraryTagsDb

_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _song(path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_LIBRARY, normalized_path=path)


def _tag(name: str = "artist", value: str = "X", namespace: str = "") -> TagRef:
    return TagRef(name=name, value=value, namespace=namespace)


def _assignment(
    name: str = "artist", value: str = "X", namespace: str = "", confidence: float = 1.0
) -> SongTagAssignment:
    return SongTagAssignment(
        name=name, value=value, namespace=namespace, confidence=confidence, source="nomarr", song=_song()
    )


def _make_tags_db() -> tuple[LibraryTagsDb, MagicMock, MagicMock, MagicMock, MagicMock]:
    tag_repo = MagicMock()
    song_tag_repo = MagicMock()
    song_repo = MagicMock()
    library_repo = MagicMock()
    library_repo.get_library_by_uuid.return_value = {"id": 1}
    library_repo.get_library_ids_by_uuids.return_value = {_LIBRARY.library_uuid: 1}
    song_repo.get_song_by_normalized_path.return_value = {"id": 7}
    song_repo.get_song_ids_by_normalized_paths.return_value = {(1, "a.mp3"): 7}
    db = LibraryTagsDb(
        session=MagicMock(),
        tag_repo=tag_repo,
        song_tag_repo=song_tag_repo,
        song_repo=song_repo,
        library_repo=library_repo,
        song_state_repo=MagicMock(),
    )
    return db, tag_repo, song_tag_repo, song_repo, library_repo


@pytest.mark.unit
class TestReplaceIdempotence:
    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
    def test_replace_song_tags_missing_song_is_noop(self) -> None:
        db, _, song_tag_repo, song_repo, _ = _make_tags_db()
        song_repo.get_song_by_normalized_path.return_value = None

        db.replace_song_tags(_song(), [_assignment()])

        song_tag_repo.replace_song_tags.assert_not_called()


@pytest.mark.unit
class TestRelinkDuplicateSafe:
    @pytest.mark.spec("20261222-023510-relinking-a-tag-is-duplicate-safe-and-reports-moved-skipped-and-orphaned")
    @pytest.mark.proves("all as moved, skipped and orphaned counts in the typed result")
    def test_maps_moved_skipped_orphaned_counts(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("default", "old", "A"): 1}
        tag_repo.get_or_create_tags_batch.return_value = {("default", "new", "B"): 2}
        song_tag_repo.relink_song_tags.return_value = {"moved": 3, "skipped": 2, "source_orphaned": 1}

        result = db.relink_tags(_tag("old", "A"), _tag("new", "B"))

        assert result == RelinkResult(moved=3, skipped=2, source_orphaned=1)
        assert isinstance(result, RelinkResult)
        song_tag_repo.relink_song_tags.assert_called_once_with(1, 2, song_ids=None)

    @pytest.mark.spec("20261221-073410-relinking-can-be-limited-to-given-songs")
    @pytest.mark.proves("when limited to given songs it moves only those songs' edges")
    def test_scoped_relink_resolves_song_ids(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("default", "old", "A"): 1}
        tag_repo.get_or_create_tags_batch.return_value = {("default", "new", "B"): 2}
        song_tag_repo.relink_song_tags.return_value = {"moved": 1, "skipped": 0, "source_orphaned": 0}

        db.relink_tags(_tag("old", "A"), _tag("new", "B"), songs=[_song()])

        song_tag_repo.relink_song_tags.assert_called_once_with(1, 2, song_ids=[7])

    @pytest.mark.spec("20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-")
    @pytest.mark.proves("Relinking when the source tag is absent moves 0, skips 0, orphans 0 and creates no target.")
    def test_missing_source_returns_zero_result_and_no_creates(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {}

        result = db.relink_tags(_tag("old", "A"), _tag("new", "B"))

        assert result == RelinkResult(moved=0, skipped=0, source_orphaned=0)
        tag_repo.get_or_create_tags_batch.assert_not_called()
        song_tag_repo.relink_song_tags.assert_not_called()


@pytest.mark.unit
class TestRemoveAndOrphanCleanup:
    @pytest.mark.spec("20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references")
    @pytest.mark.proves("removes the assignments and then runs orphan cleanup")
    def test_remove_all_cleans_orphans_and_replaces_with_empty(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()

        db.remove_song_tags(_song())

        song_tag_repo.replace_song_tags.assert_called_once_with(7, [])
        tag_repo.cleanup_orphaned_tags.assert_called_once_with()

    @pytest.mark.spec("20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references")
    @pytest.mark.proves("removes the assignments and then runs orphan cleanup")
    def test_remove_specific_identities_resolves_and_cleans(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("default", "artist", "X"): 5}

        db.remove_song_tags(_song(), [_tag()])

        song_tag_repo.remove_tags_from_song.assert_called_once_with(7, [5])
        tag_repo.cleanup_orphaned_tags.assert_called_once_with()

    @pytest.mark.spec("20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references")
    @pytest.mark.proves("specific tag identities including ones that do not resolve")
    def test_remove_specific_unresolved_skips_edge_but_cleans(self) -> None:
        db, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {}

        db.remove_song_tags(_song(), [_tag()])

        song_tag_repo.remove_tags_from_song.assert_not_called()
        tag_repo.cleanup_orphaned_tags.assert_called_once_with()

    @pytest.mark.spec("20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation")
    @pytest.mark.proves("reports how many it found and deleted")
    def test_cleanup_orphaned_tags_reports_typed_counts(self) -> None:
        db, tag_repo, _, _, _ = _make_tags_db()
        tag_repo.get_orphaned_tag_ids.return_value = [1, 2, 3]
        tag_repo.delete_tags_by_ids.return_value = 3

        result = db.admin_cleanup_orphaned_tags()

        assert isinstance(result, TagCleanupResult)
        assert (result.deleted, result.orphaned) == (3, 3)
        tag_repo.delete_tags_by_ids.assert_called_once_with([1, 2, 3])


@pytest.mark.unit
class TestSearchesAndStatistics:
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.proves("neither boundary exposes persistence identifiers or row-shaped objects as domain tags")
    def test_list_tags_returns_domain_identities(self) -> None:
        db, tag_repo, _, _, _ = _make_tags_db()
        tag_repo.list_tags.return_value = [{"id": 1, "name": "genre", "value": "Rock", "namespace": ""}]

        result = db.list_tags(name="genre")

        assert result == (_tag("genre", "Rock"),)
        assert isinstance(result[0], TagRef)
        tag_repo.list_tags.assert_called_once_with(name="genre", search=None, limit=None, offset=0)

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.proves("neither boundary exposes persistence identifiers or row-shaped objects as domain tags")
    def test_list_tags_with_song_count_returns_usage(self) -> None:
        db, tag_repo, _, _, _ = _make_tags_db()
        tag_repo.list_tags_with_song_count.return_value = [
            {"id": 1, "name": "genre", "value": "Rock", "namespace": "", "song_count": 4}
        ]

        result = db.list_tags_with_song_count(name="genre")

        assert result == (TagUsage(identity=_tag("genre", "Rock"), song_count=4),)
        assert isinstance(result[0], TagUsage)
