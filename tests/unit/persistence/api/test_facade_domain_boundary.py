# mypy: disable-error-code=func-returns-value
"""Spec-first domain-boundary tests for the song/tag intent facades.

These tests are **SPEC-FIRST**: they assert the canonical song/tag domain contract
implied by ADR-032, ADR-041, and ADR-043. The scope is narrowed to the **song-tag
slice** only; folders, ML/vectors/streams, and worker claims are intentionally out of
scope here.

The contract:
- Facades return frozen/slotted domain values and never repository TypedDict rows
  (``SongRow``, ``TagRow``) or raw edge dictionaries.
- Facade inputs are typed domain commands / value objects, never arbitrary
  column-shaped dictionaries.
- Song identity is ``(library identity, normalized_path)`` (ADR-043 natural key);
  absolute path is a maintained detail.

QA / executor note: do NOT weaken an assertion to make it pass early; that would
silently re-open the ADR-032/041 boundary. Assertions that already pass pin the
domain behavior that must be preserved.

Binding signature adaptations:
- ``find_or_create_tag`` renamed to ``ensure_tag`` (same assertion body).
- ``list_tags_by_name`` folded into ``list_tags(name=...)`` (binding hard-cut).
- ``list_song_tag_edges`` removed (binding hard-cut: no edge-list method at the
  facade); the leak test now asserts the method is gone.
- ``SongIdentity(library_id=...)`` -> ``SongIdentity(library=LibraryIdentity(...))``
  (natural library identity gate).
- ``list_tags_for_song`` / ``list_genre_tags_for_songs`` / ``list_song_tags_for_songs``
  accept ``Sequence[SongIdentity]``; ``assignment.song_id`` -> ``assignment.song``.
"""

from __future__ import annotations

import dataclasses
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongScanUpdate,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.persistence.api.library import LibraryDb
from nomarr.persistence.api.library_songs import LibrarySongsDb
from nomarr.persistence.api.library_tags import LibraryTagsDb

# ── constructors ────────────────────────────────────────────────────────────

_TEST_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _song(normalized_path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_TEST_LIBRARY, normalized_path=normalized_path)


def _make_tags_db() -> tuple[LibraryTagsDb, MagicMock, MagicMock]:
    tag_repo = MagicMock()
    song_tag_repo = MagicMock()
    song_repo = MagicMock()
    library_repo = MagicMock()
    # Default UUID resolution (ADR-048): library_uuid -> library_id 1 and
    # normalized path -> song_id 7, so tag reads resolve without per-test setup.
    # Both the scalar and set-based resolvers are stubbed.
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
    return tags, tag_repo, song_tag_repo


def _make_library_db() -> tuple[LibraryDb, LibraryTagsDb, MagicMock, MagicMock]:
    tag_repo = MagicMock()
    song_tag_repo = MagicMock()
    song_repo = MagicMock()
    library_repo = MagicMock()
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
    songs = LibrarySongsDb(
        session=MagicMock(),
        song_repo=MagicMock(),
        folder_repo=MagicMock(),
        song_state_repo=MagicMock(),
        song_hydration_repo=MagicMock(),
        library_repo=library_repo,
    )
    db = LibraryDb(
        session=MagicMock(),
        songs=songs,
        tags=tags,
        scans=MagicMock(),
        regions=MagicMock(),
    )
    return db, tags, tag_repo, song_tag_repo


# ── passing baseline: tag reads already return domain values ────────────────


@pytest.mark.unit
class TestTagDomainBaseline:
    """Pin domain behavior that is already correct and must be preserved."""

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_list_tags_for_song_preserves_nom_namespace(self) -> None:
        """A ``nom`` row maps to a domain assignment carrying ``namespace == 'nom'``."""
        tags, _, song_tag_repo = _make_tags_db()
        song_tag_repo.get_tags_for_song.return_value = [
            {"name": "genre", "value": "Rock", "namespace": "nom", "confidence": 0.7, "source": "user"}
        ]
        result = tags.list_tags_for_song(_song())
        assignment = result[0]
        assert isinstance(assignment, SongTagAssignment)
        assert assignment.namespace == "nom"
        assert assignment.confidence == 0.7
        assert assignment.source == "user"

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_domain_values_expose_no_removed_metadata_or_storage_ids(self) -> None:
        """ADR-032/041: domain TagRef/SongTagAssignment carry only domain fields.

        No removed ``tags`` metadata (tier/created_at/parent_tag_id) and no
        storage primary keys (tag_id/song_id) cross the facade boundary; the
        only sanctioned edge provenance (confidence/source) is retained.
        """

        tag_ref_fields = {f.name for f in dataclasses.fields(TagRef)}
        assert tag_ref_fields == {"name", "value", "namespace"}

        assignment_fields = {f.name for f in dataclasses.fields(SongTagAssignment)}
        assert not ({"song_id", "tag_id", "tier", "created_at", "parent_tag_id"} & assignment_fields)
        assert {"confidence", "source", "name", "value", "namespace"} <= assignment_fields


# ── spec-first: reads must stop leaking repository rows / raw edges ─────────


@pytest.mark.unit
class TestTagReadRowLeaks:
    """Documented row/raw-dict leaks in tag reads (song-tag slice)."""

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_list_song_tags_for_songs_returns_domain_assignments_per_song(self) -> None:
        tags, _, song_tag_repo = _make_tags_db()
        song_tag_repo.get_tags_for_songs_batch.return_value = [
            {
                "song_id": 7,
                "tag_id": 1,
                "tag_name": "artist",
                "tag_value": "X",
                "namespace": "",
                "source": "nomarr",
                "confidence": 0.9,
            }
        ]
        song = _song()
        result = tags.list_song_tags_for_songs([song])
        assert song in result
        assignment = result[song][0]
        assert isinstance(assignment, SongTagAssignment), "spec: must return SongTagAssignment, not TagRow"
        assert assignment.name == "artist"


# ── spec-first: forwarder accepts domain identity ───────────────────────────


@pytest.mark.unit
class TestForwarderDomainIdentity:
    """The LibraryDb forwarder must accept/return domain identity, not int PKs."""

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Components, services and workflows talk to persistence only in shared domain entities")
    def test_forwarder_get_tag_accepts_tag_identity(self) -> None:
        db, _, tag_repo, _ = _make_library_db()
        tag_repo.get_tag_ids_by_identities.return_value = {("default", "artist", "X"): 11}
        tag_repo.get_tags_by_ids.return_value = [{"name": "artist", "value": "X", "namespace": ""}]
        # LibraryDb is the intent facade itself; methods are exposed directly.
        result = db.get_tag(TagRef(name="artist", value="X"))
        assert isinstance(result, TagRef), "spec: forwarder get_tag must accept/return TagRef"
        assert (result.name, result.value) == ("artist", "X")


# ── positive contract tests on the newly-defined domain commands ────────────


@pytest.mark.unit
class TestSongCommandContracts:
    """The new domain command/value objects behave as the adopted contracts."""

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_song_path_update_does_not_leak_storage_row_beyond_source_locator(self) -> None:
        # The command carries only the natural source locator identity; no
        # repository row, library_id, folder_id, song_id, or SQL payload shape is
        # exposed.
        command = SongPathUpdate(
            song_identity=_song("a.mp3"),
            new_path="/music/b.mp3",
            scan=SongScanUpdate(normalized_path="b.mp3", file_size=1, modified_time=1),
        )
        assert not hasattr(command, "song_id")
        assert not hasattr(command, "library_id")
        assert not hasattr(command, "folder_id")
        assert not hasattr(command.scan, "id")


# ── unknown-library guard (ADR-048) ─────────────────────────────────────────
# ``SongIdentity.library`` is addressed by the immutable ``library_uuid``; the
# tag facade must guard the case where that UUID does not resolve (scalar +
# set-based batch) rather than fabricating a lookup. Songs whose library UUID is
# unknown resolve to nothing — never to a fabricated nullable lookup.


class TestUnknownLibraryUuidGuard:
    """A SongIdentity whose library_uuid is unknown is guarded in scalar + batch paths."""

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("it is refused or returns nothing")
    def test_scalar_resolution_omits_unknown_library_uuid(self) -> None:
        tags, tag_repo, song_tag_repo = _make_tags_db()
        tags._library_repo.get_library_by_uuid.return_value = None
        song = SongIdentity(
            library=LibraryIdentity(
                library_uuid="08042357-9a97-5066-a9bf-bcab3b77ec8b", name="TestLib", root_path="/music"
            ),
            normalized_path="a.mp3",
        )

        result = tags.list_tags_for_song(song)

        assert result == ()
        # No song lookup is attempted once the library UUID is unknown.
        tag_repo.list_tags.assert_not_called()
        song_tag_repo.get_tags_for_song.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("it is refused or returns nothing")
    def test_batch_resolution_skips_unknown_library_uuid_songs(self) -> None:
        tags, _, song_tag_repo = _make_tags_db()
        with_path = _song("a.mp3")
        unknown = SongIdentity(
            library=LibraryIdentity(
                library_uuid="08042357-9a97-5066-a9bf-bcab3b77ec8b", name="Other", root_path="/other"
            ),
            normalized_path="b.mp3",
        )
        song_tag_repo.get_tags_for_songs_batch.return_value = [
            {"song_id": 7, "tag_id": 1, "tag_name": "artist", "tag_value": "X", "namespace": "", "confidence": 1.0}
        ]

        result = tags.list_song_tags_for_songs([with_path, unknown])

        # Only the resolvable (known UUID) song contributes results; the unknown
        # library song is silently skipped and never reaches the repo.
        assert set(result) == {with_path}
        song_tag_repo.get_tags_for_songs_batch.assert_called_once()
