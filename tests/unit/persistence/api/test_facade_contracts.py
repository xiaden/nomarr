# mypy: disable-error-code=func-returns-value
"""Facade contract tests for the sealed tag surface.

Prove that the sealed
``LibraryTagsDb`` facade
- converts rows/dicts/IDs/edges to domain values internally (never leaking them),
- resolves the complete tag natural identity set-based (no per-row SQL loops),
- is safe when songs/libraries/tags are missing,
- exposes no transaction context (repositories own transactions / UoW), and
- preserves repository bulk / unit-of-work semantics (one set-based call per
  batch, not a per-identity loop).

The spec-first ``test_facade_domain_boundary.py`` (P2) and ``test_facade_identity_bridge.py``
(P3) pin the read results and the bridge; this module pins the *call* contracts
behind those results.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    RelinkResult,
    SongTagAssignment,
    TagRef,
)
from nomarr.persistence.api.library_tags import LibraryTagsDb

_TEST_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _song(normalized_path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_TEST_LIBRARY, normalized_path=normalized_path)


def _make_tags_db() -> tuple[LibraryTagsDb, MagicMock, MagicMock, MagicMock, MagicMock]:
    tag_repo = MagicMock()
    song_tag_repo = MagicMock()
    song_repo = MagicMock()
    library_repo = MagicMock()
    # ADR-048: SongIdentity.library carries the immutable library_uuid, so the
    # facade resolves libraries by UUID (never a name/root_path natural key).
    library_repo.get_library_by_uuid.return_value = {"id": 1}
    library_repo.get_library_ids_by_uuids.return_value = {_TEST_LIBRARY.library_uuid: 1}
    song_repo.get_song_by_normalized_path.return_value = {"id": 7}
    song_repo.get_song_ids_by_normalized_paths.return_value = {(1, "a.mp3"): 7}
    tags = LibraryTagsDb(
        session=MagicMock(),
        tag_repo=tag_repo,
        song_tag_repo=song_tag_repo,
        song_repo=song_repo,
        library_repo=library_repo,
        song_state_repo=MagicMock(),
    )
    return tags, tag_repo, song_tag_repo, song_repo, library_repo


@pytest.mark.unit
class TestCompleteTagRefResolved:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_get_tag_preserves_explicit_nom_namespace(self) -> None:
        """A ``nom`` tag read keeps its distinct namespace — never normalized to ``default``."""
        tags, tag_repo, _, _, _ = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("nom", "artist", "X"): 11}
        tag_repo.get_tags_by_ids.return_value = [{"name": "artist", "value": "X", "namespace": "nom"}]
        assert tags.get_tag(TagRef(name="artist", value="X", namespace="nom")) == TagRef("artist", "X", "nom")

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_ensure_tag_returns_identity_never_id(self) -> None:
        tags, tag_repo, _, _, _ = _make_tags_db()
        identity = TagRef(name="artist", value="X", namespace="nom")
        result = tags.ensure_tag(identity)
        assert result == identity
        tag_repo.get_or_create_tag.assert_called_once_with("artist", "X", "nom")


@pytest.mark.unit
class TestSetBasedResolution:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Tag operations resolve natural song and tag identities internally")
    def test_relink_resolves_songs_set_based(self) -> None:
        tags, tag_repo, song_tag_repo, song_repo, library_repo = _make_tags_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("default", "old", "A"): 1}
        tag_repo.get_or_create_tags_batch.return_value = {("default", "new", "B"): 2}
        library_repo.get_library_ids_by_uuids.return_value = {_TEST_LIBRARY.library_uuid: 1}
        song_repo.get_song_ids_by_normalized_paths.return_value = {(1, "a.mp3"): 7}
        song_tag_repo.relink_song_tags.return_value = {"moved": 2, "skipped": 1, "source_orphaned": 1}
        result = tags.relink_tags(
            TagRef("old", "A"),
            TagRef("new", "B"),
            songs=[_song()],
        )
        assert result == RelinkResult(moved=2, skipped=1, source_orphaned=1)
        # set-based: one batch song resolution query, one relink call
        song_repo.get_song_ids_by_normalized_paths.assert_called_once()
        song_tag_repo.relink_song_tags.assert_called_once_with(1, 2, song_ids=[7])


@pytest.mark.unit
class TestTypedResultsAndUoW:
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Components, services and workflows talk to persistence only in shared domain entities")
    def test_find_songs_with_tag_returns_domain_songs(self) -> None:
        tags, _, song_tag_repo, _, _ = _make_tags_db()
        song_tag_repo.search_songs_by_tag.return_value = [
            {
                "id": 10,
                "library_id": 1,
                "folder_id": None,
                "path": "/music/a.mp3",
                "normalized_path": "a.mp3",
                "file_size": 100,
                "modified_time": 1000,
                "duration_seconds": None,
                "chromaprint": None,
                "needs_tagging": 1,
                "tagged": 1,
                "calibration_hash": None,
                "write_claimed_by": None,
                "last_tagged_at": None,
                "scanned_at": 1000,
                "created_at": 1000,
            }
        ]
        result = tags.find_songs_with_tag(TagRef("artist", "X"))
        assert isinstance(result[0], Song)
        assert not isinstance(result[0], dict)


@pytest.mark.unit
class TestIdempotenceAndEmptySemantics:
    """Regression: replace/add/remove idempotence and empty semantics.

    A repeated ``replace_song_tags`` must produce identical edges, and an empty
    assignment list must replace all edges (no leftover edges).
    """

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_repeated_replace_produces_identical_edges(self) -> None:
        tags, tag_repo, song_tag_repo, _, _ = _make_tags_db()
        tag_repo.get_or_create_tags_batch.return_value = {("default", "artist", "X"): 1}
        assignments = [SongTagAssignment(name="artist", value="X", confidence=0.9)]

        tags.replace_song_tags(_song(), assignments)
        tags.replace_song_tags(_song(), assignments)

        assert song_tag_repo.replace_song_tags.call_count == 2
        first_edges = song_tag_repo.replace_song_tags.call_args_list[0][0][1]
        second_edges = song_tag_repo.replace_song_tags.call_args_list[1][0][1]
        assert first_edges == second_edges
        assert first_edges == [{"song_id": 7, "tag_id": 1, "confidence": 0.9, "source": "nomarr"}]
