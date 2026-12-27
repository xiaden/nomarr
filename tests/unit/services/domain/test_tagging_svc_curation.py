"""Tests for tag curation operations in ``nomarr.facades.tagging``."""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
from nomarr.helpers.constants.file_states import (
    STATE_NOT_WRITTEN,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import RelinkResult, SongTagAssignment, TagRef
from nomarr.helpers.dto.tag_curation_dto import AddResult, MergeResult, RemoveResult, RenameResult, SplitResult
from nomarr.helpers.song_locator_codec import encode_song_locator


def _make_service(*, db: MagicMock | None = None) -> TaggingFacade:
    """Build a minimal TaggingFacade for curation tests."""
    return TaggingFacade(
        database=db or MagicMock(),
        cfg=TaggingFacadeConfig(
            models_dir="models",
            namespace="nom",
            version_tag_key="nom:version",
        ),
        pipeline=MagicMock(),
        config_service=MagicMock(),
    )


def _song(song_id: int) -> Song:
    """Build a minimal domain ``Song`` for facade song-read mocks."""
    return Song(
        path=f"/music/{song_id}.flac",
        normalized_path=f"music/{song_id}.flac",
        file_size=0,
        modified_time=0,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


_LIBRARY = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c", name="music", root_path="/music")


def _song_identity(song_id: int) -> SongIdentity:
    """Semantic locator matching the ``_token`` helper for one test fixture."""
    return SongIdentity(library=_LIBRARY, normalized_path=f"{song_id}.flac")


def _token(song_id: int) -> str:
    """Opaque ``nom1`` SongLocator token for one test fixture."""
    return encode_song_locator(_song_identity(song_id))


def _stub_song_lookup(service: TaggingFacade) -> None:
    """Stub the library-by-uuid read used to decode song locator tokens."""
    service.db.library.get_library_by_uuid = MagicMock(return_value=Library(name="music", root_path="/music"))


def _present(service: TaggingFacade, *identities: TagRef) -> MagicMock:
    """Stub the natural-facade lookup so exactly ``identities`` exist for curation.

    Returns the ``get_tag`` mock so callers can assert on it with full typing.
    """
    get_tag = MagicMock(side_effect=lambda ref: ref if ref in identities else None)
    service.db.library.get_tag = get_tag
    return get_tag


class TestRenameTag:
    """Tests for ``TaggingCurationMixin.rename_tag``."""

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_tag_success(self) -> None:
        """Renaming to a value nobody uses moves the songs and does not report a merge.

        The UI tells the user whether a rename folded two values together, so the flag must be true
        only then.
        """
        service = _make_service()
        source = TagRef(name="genre", value="genre", namespace="default")
        target = TagRef(name="genre", value="music_genre", namespace="default")
        get_tag = _present(service, source)
        service.db.library.ensure_tag = MagicMock(return_value=target)
        service.db.library.find_songs_with_tag = MagicMock(return_value=(_song(10), _song(20)))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=5, skipped=0, source_orphaned=1),
            ),
            patch(
                "nomarr.facades.tagging.curation.locators_for_carriers",
                return_value=[_song_identity(10), _song_identity(20)],
            ),
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
        ):
            result = service.rename_tag(source, "music_genre")

        assert result == RenameResult(added_tags=1, changed_song_tags=5, removed_song_tags=0, removed_tags=1)
        # Both songs are marked not-written in one batched transition (none is tags-current here).
        assert mock_transition.call_count == 1
        assert mock_transition.call_args.args[1:] == (
            [_song_identity(10), _song_identity(20)],
            "written",
            "not_written",
        )
        get_tag.assert_any_call(source)
        service.db.library.ensure_tag.assert_called_once_with(
            TagRef(name="genre", value="music_genre", namespace="default")
        )

    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_tag_rejects_nom_prefix(self) -> None:
        """Renaming a nom: tag should raise ValueError before any mutation (ADR-009)."""
        service = _make_service()
        nom = TagRef(name="nom:genre", value="x", namespace="nom")
        _present(service, nom)
        service.db.library.ensure_tag = MagicMock()
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
            ) as mock_relink,
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
            pytest.raises(ValueError, match="read-only"),
        ):
            service.rename_tag(nom, "new_value")

        # No partial mutation: validation fails before the target is created or edges relinked.
        service.db.library.ensure_tag.assert_not_called()
        mock_relink.assert_not_called()
        mock_transition.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_tag_missing_identity_is_no_partial_mutation(self) -> None:
        """A missing source identity raises before the target is created."""
        service = _make_service()
        service.db.library.get_tag = MagicMock(return_value=None)
        service.db.library.ensure_tag = MagicMock()
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
            ) as mock_relink,
            pytest.raises(ValueError, match="Tag not found"),
        ):
            service.rename_tag(TagRef(name="genre", value="missing", namespace="default"), "new_value")

        service.db.library.ensure_tag.assert_not_called()
        mock_relink.assert_not_called()

    @pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
    @pytest.mark.proves("its text is replaced by a fixed generic message and the full exception is logged")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_refusal_texts_carry_no_tag_names_values_or_ids(self) -> None:
        """Spec: the validation message is fixed client-safe text, never the tag handle's name or value."""
        service = _make_service()
        service.db.library.get_tag = MagicMock(return_value=None)
        with pytest.raises(ValueError, match="Tag not found") as missing:
            service.rename_tag(TagRef(name="secretname", value="secretvalue", namespace="default"), "x")
        nom = TagRef(name="nom:secretname", value="secretvalue", namespace="nom")
        _present(service, nom)
        with pytest.raises(ValueError, match="read-only") as read_only:
            service.rename_tag(nom, "x")
        for raised in (missing, read_only):
            assert "secret" not in str(raised.value)

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_merge_with_a_missing_later_source_moves_nothing(self) -> None:
        """Every source is checked before any is merged, so a missing one leaves the others where they were."""
        service = _make_service()
        canonical = TagRef(name="genre", value="rock", namespace="default")
        present = TagRef(name="genre", value="Rock", namespace="default")
        _present(service, canonical, present)
        service.db.library.find_songs_with_tag = MagicMock(return_value=())
        with (
            patch("nomarr.facades.tagging.curation.relink_tag_edges") as mock_relink,
            patch("nomarr.facades.tagging.curation.transition_song_state") as mock_transition,
            pytest.raises(ValueError, match="Tag not found"),
        ):
            service.merge_tags([present, TagRef(name="genre", value="missing", namespace="default")], canonical)

        mock_relink.assert_not_called()
        mock_transition.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_split_naming_a_song_of_an_unknown_library_creates_no_tag(self) -> None:
        """Songs are resolved before the target tag is created, so a refused split leaves no new tag."""
        service = _make_service()
        source = TagRef(name="genre", value="rock", namespace="default")
        _present(service, source)
        service.db.library.get_library_by_uuid = MagicMock(return_value=None)
        service.db.library.ensure_tag = MagicMock()
        with (
            patch("nomarr.facades.tagging.curation.relink_tag_edges") as mock_relink,
            pytest.raises(ValueError, match="Unknown library"),
        ):
            service.split_tag(source, [_token(1)], "Rock")

        service.db.library.ensure_tag.assert_not_called()
        mock_relink.assert_not_called()

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_target_collision_merges_into_existing(self) -> None:
        """Renaming onto an existing target merges (collision-safe) via the facade relink."""
        service = _make_service()
        source = TagRef(name="genre", value="old", namespace="default")
        existing = TagRef(name="genre", value="new", namespace="default")
        _present(service, source, existing)
        service.db.library.ensure_tag = MagicMock(return_value=existing)  # target already exists
        service.db.library.find_songs_with_tag = MagicMock(return_value=(_song(10),))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=2, skipped=1, source_orphaned=1),
            ) as mock_relink,
            patch(
                "nomarr.facades.tagging.curation.locators_for_carriers",
                return_value=[_song_identity(10)],
            ),
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            result = service.rename_tag(source, "new")

        # No tag was added: the target pre-existed. The song that already carried it lost only the old
        # value (collision deletions are the facade's typed skipped/moved contract, ADR-014).
        assert result == RenameResult(added_tags=0, changed_song_tags=2, removed_song_tags=1, removed_tags=1)
        mock_relink.assert_called_once_with(service.db, source, existing)
        service.db.library.find_songs_with_tag.assert_called_once_with(source, limit=None)

    @pytest.mark.spec("20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file")
    @pytest.mark.proves("it is queued before a curation change lands")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_relink_failure_leaves_songs_queued_for_rewrite(self) -> None:
        """A relink failure propagates after the source's songs were queued for rewrite.

        A curated song is never left moved but unwritten; an extra pending write is harmless.
        """
        service = _make_service()
        source = TagRef(name="genre", value="old", namespace="default")
        target = TagRef(name="genre", value="new", namespace="default")
        _present(service, source)
        service.db.library.ensure_tag = MagicMock(return_value=target)
        service.db.library.find_songs_with_tag = MagicMock(return_value=(_song(10),))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                side_effect=RuntimeError("relink failed"),
            ),
            patch(
                "nomarr.facades.tagging.curation.locators_for_carriers",
                return_value=[_song_identity(10)],
            ),
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
            pytest.raises(RuntimeError, match="relink failed"),
        ):
            service.rename_tag(source, "new")

        service.db.library.find_songs_with_tag.assert_called_once_with(source, limit=None)
        assert mock_transition.called


class TestMergeTags:
    """Tests for ``TaggingCurationMixin.merge_tags``."""

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_merge_tags_success(self) -> None:
        """A merge reports the songs moved, the songs that already had the canonical value, and the sources gone."""
        service = _make_service()
        canonical = TagRef(name="genre", value="genre", namespace="default")
        source = TagRef(name="genre", value="rock", namespace="default")
        service.db.library.get_tag = MagicMock(side_effect=[canonical, source])
        service.db.library.find_songs_with_tag = MagicMock(return_value=(_song(10),))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=3, skipped=2, source_orphaned=1),
            ),
            patch(
                "nomarr.facades.tagging.curation.locators_for_carriers",
                return_value=[_song_identity(10)],
            ),
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
        ):
            result = service.merge_tags([source], canonical)

        assert result == MergeResult(changed_song_tags=3, removed_song_tags=2, removed_tags=1)
        mock_transition.assert_called_once()
        service.db.library.get_tag.assert_has_calls([call(canonical), call(source)])

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("Every count an operation can produce is reported, zeros included")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_merge_tags_skips_self_reference(self) -> None:
        """Source list containing only the canonical tag should skip it without any merging."""
        service = _make_service()
        canonical = TagRef(name="genre", value="genre", namespace="default")
        get_tag = _present(service, canonical)
        service.db.library.find_songs_with_tag = MagicMock(return_value=())
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
            ) as mock_relink,
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ),
        ):
            result = service.merge_tags([canonical], canonical)

        assert result == MergeResult(changed_song_tags=0, removed_song_tags=0, removed_tags=0)
        # Canonical resolved once; the self-referencing source is skipped without relink.
        get_tag.assert_called_once_with(canonical)
        mock_relink.assert_not_called()

    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_merge_tags_rejects_nom_prefix(self) -> None:
        """Merging into a nom: canonical tag should raise ValueError (ADR-009)."""
        service = _make_service()
        nom = TagRef(name="nom:genre", value="x", namespace="nom")
        _present(service, nom)
        service.db.library.find_songs_with_tag = MagicMock(return_value=())
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
            ) as mock_relink,
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
            pytest.raises(ValueError, match="read-only"),
        ):
            service.merge_tags([TagRef(name="genre", value="rock", namespace="default")], nom)

        # Validation of the canonical tag fails before any source is relinked.
        mock_relink.assert_not_called()
        mock_transition.assert_not_called()


class TestSplitTag:
    """Tests for ``TaggingCurationMixin.split_tag``."""

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_split_tag_success(self) -> None:
        """A split reports the move, the new tag, and requested songs that are missing or lack the value."""
        service = _make_service()
        _stub_song_lookup(service)
        source = TagRef(name="genre", value="genre", namespace="default")
        get_tag = _present(service, source)
        # Song 10 carries the value, song 20 only another genre, song 30 is not in the library.
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                _song_identity(10): (SongTagAssignment(name="genre", value="genre"),),
                _song_identity(20): (SongTagAssignment(name="genre", value="other"),),
            }
        )
        service.db.library.ensure_tag = MagicMock(return_value=TagRef(name="genre", value="rock", namespace="default"))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=1, skipped=0, source_orphaned=0),
            ),
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
        ):
            result = service.split_tag(source, [_token(10), _token(20), _token(30)], "rock")

        assert result == SplitResult(
            added_tags=1,
            changed_song_tags=1,
            removed_song_tags=0,
            removed_tags=0,
            missing_songs=1,
            missing_song_tags=1,
        )
        # Both songs are marked not-written in one batched transition (none is tags-current here).
        assert mock_transition.call_count == 1
        get_tag.assert_any_call(source)
        # The split creates an ordinary target in the literal "default" namespace.
        service.db.library.ensure_tag.assert_called_once_with(TagRef(name="genre", value="rock", namespace="default"))

    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_split_tag_rejects_nom_prefix(self) -> None:
        """Splitting a nom: tag should raise ValueError (ADR-009)."""
        service = _make_service()
        nom = TagRef(name="nom:genre", value="x", namespace="nom")
        _present(service, nom)
        service.db.library.ensure_tag = MagicMock()
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
            ) as mock_relink,
            pytest.raises(ValueError, match="read-only"),
        ):
            service.split_tag(nom, ["10"], "rock")

        service.db.library.ensure_tag.assert_not_called()
        mock_relink.assert_not_called()

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("Every count an operation can produce is reported, zeros included")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_split_tag_existing_target_does_not_report_new_created(self) -> None:
        """Splitting onto the source's own identity adds no tag and moves nothing."""
        service = _make_service()
        _stub_song_lookup(service)
        source = TagRef(name="genre", value="rock", namespace="default")
        _present(service, source)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={_song_identity(10): (SongTagAssignment(name="genre", value="rock"),)}
        )
        service.db.library.ensure_tag = MagicMock(return_value=source)
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=0, skipped=0, source_orphaned=0),
            ),
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            result = service.split_tag(source, [_token(10)], "rock")

        assert result == SplitResult(
            added_tags=0,
            changed_song_tags=0,
            removed_song_tags=0,
            removed_tags=0,
            missing_songs=0,
            missing_song_tags=0,
        )


class TestUpdateSongTags:
    """Tests for ``TaggingCurationMixin.update_song_tags``."""

    @pytest.mark.spec("20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file")
    @pytest.mark.proves("A song whose tags change stays queued until its file holds them")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_curated_song_is_marked_not_fresh_for_file_write(self) -> None:
        """Curation must enqueue the song in the reconciliation stale state."""
        service = _make_service()
        _stub_song_lookup(service)
        si = _song_identity(1)
        token = _token(1)
        service.db.library.list_tags_for_song = MagicMock(return_value=[])
        service.db.library.list_song_tags_for_songs = MagicMock(return_value={si: ()})
        service.db.library.get_tag = MagicMock(return_value=None)
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        service.db.app.song_state_memberships = MagicMock(
            side_effect=lambda songs: {s: {STATE_WRITTEN, STATE_TAGS_CURRENT} for s in songs}
        )
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags"),
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
        ):
            service.update_song_tags(token, "genre", ["rock"])

        assert [call.args[1:] for call in transition.call_args_list] == [
            ([si], STATE_WRITTEN, STATE_NOT_WRITTEN),
            ([si], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH),
        ]

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_song_tags_success(self) -> None:
        """An update returns the tag list and what it did: values added, values dropped, tags created and deleted."""
        service = _make_service()
        _stub_song_lookup(service)
        si = _song_identity(1)
        token = _token(1)
        # Before: rock + jazz. After: rock + blues. "blues" is a new tag; "jazz" was its last carrier.
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                si: (
                    SongTagAssignment(name="genre", value="rock"),
                    SongTagAssignment(name="genre", value="jazz"),
                    SongTagAssignment(name="artist", value="Someone"),
                )
            }
        )
        service.db.library.get_tag = MagicMock(
            side_effect=lambda ref: None if ref.value == "blues" else ref,
        )
        service.db.library.delete_unused_tags = MagicMock(return_value=1)
        service.db.library.list_tags_for_song = MagicMock(
            return_value=[
                SongTagAssignment(name="genre", value="rock", namespace="default"),
                SongTagAssignment(name="genre", value="blues", namespace="default"),
            ]
        )
        with (
            patch(
                "nomarr.facades.tagging.curation.set_song_tags",
            ) as mock_set,
            patch(
                "nomarr.facades.tagging.curation.transition_song_state",
            ) as mock_transition,
        ):
            result = service.update_song_tags(token, "genre", ["rock", "blues"])

        assert result == {
            "file_id": token,
            "name": "genre",
            "tags": [
                {"key": "genre", "value": "rock", "tag_type": "string", "is_nomarr": False},
                {"key": "genre", "value": "blues", "tag_type": "string", "is_nomarr": False},
            ],
            "added_song_tags": 1,
            "removed_song_tags": 1,
            "added_tags": 1,
            "removed_tags": 1,
            "missing_songs": 0,
        }
        mock_set.assert_called_once_with(service.db, si, "genre", ["rock", "blues"])
        mock_transition.assert_called_once()

    @pytest.mark.spec("20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things")
    @pytest.mark.proves("unchanged (found already in the asked-for state, so nothing was done)")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_song_tags_with_the_same_values_changes_nothing(self) -> None:
        """Saving the values a song already has reports zeros."""
        service = _make_service()
        _stub_song_lookup(service)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={_song_identity(1): (SongTagAssignment(name="genre", value="rock"),)}
        )
        service.db.library.get_tag = MagicMock(side_effect=lambda ref: ref)
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        service.db.library.list_tags_for_song = MagicMock(return_value=[])
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags"),
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            result = service.update_song_tags(_token(1), "genre", ["rock"])

        assert {key: value for key, value in result.items() if key.endswith(("_tags", "_songs"))} == {
            "added_song_tags": 0,
            "removed_song_tags": 0,
            "added_tags": 0,
            "removed_tags": 0,
            "missing_songs": 0,
        }

    @pytest.mark.spec("20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things")
    @pytest.mark.proves("missing (asked for but not found)")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_song_tags_on_a_song_not_in_the_library_writes_nothing(self) -> None:
        """A locator naming no song reports missing_songs and writes nothing."""
        service = _make_service()
        _stub_song_lookup(service)
        service.db.library.list_song_tags_for_songs = MagicMock(return_value={})
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state") as mock_transition,
        ):
            result = service.update_song_tags(_token(1), "genre", ["rock"])

        assert result["missing_songs"] == 1
        assert result["added_song_tags"] == 0
        mock_set.assert_not_called()
        mock_transition.assert_not_called()

    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_song_tags_rejects_nom_prefix(self) -> None:
        """Updating with a nom: name should raise ValueError (ADR-009)."""
        service = _make_service()
        with pytest.raises(ValueError, match="read-only"):
            service.update_song_tags("1", "nom:genre", ["rock"])


class TestSongIdentityFromToken:
    """Tests for ``TaggingCurationMixin._song_identity_from_token``."""

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("it is refused or returns nothing")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_unknown_library_token_raises_value_error(self) -> None:
        """A syntactically valid token for a missing library is a not-found error."""
        service = _make_service()
        service.db.library.get_library_by_uuid = MagicMock(return_value=None)

        with pytest.raises(ValueError, match="Unknown library"):
            service._song_identity_from_token(_token(1))

        service.db.library.get_library_by_uuid.assert_called_once()


class TestRemoveTag:
    """Tests for ``TaggingCurationMixin.remove_tag``."""

    # Spec: Curate's "remove" takes one genre value off songs and keeps their other genres.
    @pytest.mark.spec("20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file")
    @pytest.mark.proves("A song whose tags change stays queued until its file holds them")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_remove_keeps_the_songs_other_values_and_marks_them_for_writing(self) -> None:
        service = _make_service()
        _stub_song_lookup(service)
        artcore = TagRef(name="genre", value="Artcore", namespace="default")
        _present(service, artcore)
        song = _song_identity(10)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                song: (
                    SongTagAssignment(name="genre", value="Artcore"),
                    SongTagAssignment(name="genre", value="Electronic"),
                    SongTagAssignment(name="genre_extra", value="Artcore"),
                )
            }
        )
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state") as mock_transition,
        ):
            result = service.remove_tag(artcore, [_token(10)])

        assert result == RemoveResult(removed_song_tags=1, removed_tags=0, missing_songs=0, missing_song_tags=0)
        mock_set.assert_called_once_with(service.db, [{"song": song, "name": "genre", "values": ["Electronic"]}])
        service.db.library.delete_unused_tags.assert_called_once_with([artcore])
        mock_transition.assert_any_call(service.db, [song], STATE_WRITTEN, STATE_NOT_WRITTEN)

    # Spec: songs that don't carry the value are left alone (not rewritten, not marked).
    @pytest.mark.spec("20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things")
    @pytest.mark.proves("missing (asked for but not found)")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_remove_skips_songs_without_the_value(self) -> None:
        service = _make_service()
        _stub_song_lookup(service)
        artcore = TagRef(name="genre", value="Artcore", namespace="default")
        _present(service, artcore)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={_song_identity(10): (SongTagAssignment(name="genre", value="Rock"),)}
        )
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state") as mock_transition,
        ):
            # Song 10 lacks the value; song 20 is not in the library.
            result = service.remove_tag(artcore, [_token(10), _token(20)])

        assert result == RemoveResult(removed_song_tags=0, removed_tags=0, missing_songs=1, missing_song_tags=1)
        mock_set.assert_called_once_with(service.db, [])
        mock_transition.assert_not_called()

    # Spec: Nomarr's own nom: tags come from the models and are never curated (ADR-009).
    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_remove_rejects_nom_tags(self) -> None:
        service = _make_service()
        mood = TagRef(name="nom:mood-strict", value="happy", namespace="nom")
        _present(service, mood)
        with pytest.raises(ValueError, match="read-only"):
            service.remove_tag(mood)


class TestAddTag:
    """Tests for ``TaggingCurationMixin.add_tag``."""

    # Spec: Curate's "add probable genre" gives songs one more genre value and keeps the ones
    # they have; songs already carrying it are left alone; changed songs are marked for writing.
    @pytest.mark.spec("20261221-101950-a-write-changes-only-what-differs")
    @pytest.mark.proves("an unchanged song is not marked for rewriting")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_add_appends_the_value_and_marks_only_changed_songs(self) -> None:
        service = _make_service()
        _stub_song_lookup(service)
        trap = TagRef(name="genre", value="Trap", namespace="default")
        has_it, lacks_it = _song_identity(10), _song_identity(20)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                has_it: (SongTagAssignment(name="genre", value="Trap"),),
                lacks_it: (SongTagAssignment(name="genre", value="Hip Hop"),),
            }
        )
        _present(service, trap)
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state") as mock_transition,
        ):
            # Song 10 already has it, song 20 gets it, song 30 is not in the library.
            result = service.add_tag(trap, [_token(10), _token(20), _token(30)])

        assert result == AddResult(added_song_tags=1, added_tags=0, unchanged_song_tags=1, missing_songs=1)
        mock_set.assert_called_once_with(
            service.db, [{"song": lacks_it, "name": "genre", "values": ["Hip Hop", "Trap"]}]
        )
        mock_transition.assert_any_call(service.db, [lacks_it], STATE_WRITTEN, STATE_NOT_WRITTEN)

    # Spec: Nomarr's own nom: tags come from the models and are never curated (ADR-009).
    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_add_rejects_nom_tags(self) -> None:
        service = _make_service()
        with pytest.raises(ValueError):
            service.add_tag(TagRef(name="nom:mood-strict", value="happy", namespace="nom"), [_token(10)])


class TestArtistsFollowArtist:
    """``artists`` is written into the file together with ``artist``, so curation moves both."""

    @pytest.mark.spec("20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-")
    @pytest.mark.proves("An artist edit in Curate changes the same value in artists too")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_artist_relinks_the_same_value_of_artists(self) -> None:
        """Renaming artist X to Y also moves X to Y in ``artists``, so the file does not get the old name back."""
        service = _make_service()
        artist = TagRef(name="artist", value="X", namespace="default")
        twin = TagRef(name="artists", value="X", namespace="default")
        _present(service, artist, twin)
        service.db.library.ensure_tag = MagicMock(side_effect=lambda ref: ref)
        service.db.library.find_songs_with_tag = MagicMock(return_value=())
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=1, skipped=0, source_orphaned=1),
            ) as relink,
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            service.rename_tag(artist, "Y")

        relinked = [(c.args[1], c.args[2]) for c in relink.call_args_list]
        assert (twin, TagRef(name="artists", value="Y", namespace="default")) in relinked

    @pytest.mark.spec("20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-")
    @pytest.mark.proves("An artist edit in Curate changes the same value in artists too")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_remove_artist_takes_it_off_artists_too(self) -> None:
        """Removing artist X from a song leaves its other ``artists`` and drops X there as well."""
        service = _make_service()
        _stub_song_lookup(service)
        artist = TagRef(name="artist", value="X", namespace="default")
        _present(service, artist)
        song = _song_identity(10)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                song: (
                    SongTagAssignment(name="artist", value="X"),
                    SongTagAssignment(name="artists", value="X"),
                    SongTagAssignment(name="artists", value="Z"),
                )
            }
        )
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            service.remove_tag(artist, [_token(10)])

        assert mock_set.call_args.args[1] == [
            {"song": song, "name": "artist", "values": []},
            {"song": song, "name": "artists", "values": ["Z"]},
        ]

    @pytest.mark.spec("20261227-061835-editing-one-song-s-artist-or-artists-changes-the-same-name-in-the-other")
    @pytest.mark.proves("a name that was renamed or removed there is renamed or removed in the other too")
    @pytest.mark.spec("20261227-061835-when-one-save-sets-both-artist-and-artists-each-is-stored-as-typed")
    @pytest.mark.proves("each is stored as typed and neither follows the other")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.parametrize(
        ("display", "artists", "edit", "keep_other", "expected"),
        [
            # A renamed or cleared display artist takes its own entry in the list along; guests stay.
            ("Typo", ["Typo", "Guest"], ("artist", ["Correct"]), False, (["Correct"], ["Correct", "Guest"])),
            ("Typo", ["Typo", "Guest"], ("artist", []), False, ([], ["Guest"])),
            ("Typo", ["Guest", "Typo"], ("artist", ["Guest"]), False, (["Guest"], ["Guest"])),
            # The other way round.
            ("Typo", ["Typo", "Guest"], ("artists", ["Correct", "Guest"]), False, (["Correct"], ["Correct", "Guest"])),
            ("Typo", ["Typo", "Guest"], ("artists", ["Guest"]), False, ([], ["Guest"])),
            ("Typo", ["Typo", "Guest"], ("artists", ["Guest", "Typo"]), False, (["Typo"], ["Guest", "Typo"])),
            # Renamed and moved in one edit.
            ("Typo", ["Typo", "Guest"], ("artists", ["Guest", "Correct"]), False, (["Correct"], ["Guest", "Correct"])),
            # A display credit that is not one of the artists is its own text.
            ("A feat. B", ["A", "B"], ("artist", ["A with B"]), False, (["A with B"], ["A", "B"])),
            ("A feat. B", ["A", "B"], ("artists", ["C", "B"]), False, (["A feat. B"], ["C", "B"])),
            # Both typed in one save: each is stored as typed.
            ("Typo", ["Typo", "Guest"], ("artist", ["Correct"]), True, (["Correct"], ["Typo", "Guest"])),
            ("Typo", ["Typo", "Guest"], ("artists", ["Other", "Guest"]), True, (["Typo"], ["Other", "Guest"])),
        ],
    )
    def test_editing_one_song_keeps_artist_and_artists_in_step(
        self,
        display: str,
        artists: list[str],
        edit: tuple[str, list[str]],
        keep_other: bool,
        expected: tuple[list[str], list[str]],
    ) -> None:
        service = _make_service()
        _stub_song_lookup(service)
        song = _song_identity(1)
        stored = {"artist": [display], "artists": artists}
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={song: tuple(SongTagAssignment(name=n, value=v) for n, vs in stored.items() for v in vs)}
        )
        service.db.library.list_tags_for_song = MagicMock(return_value=[])
        service.db.library.delete_unused_tags = MagicMock(return_value=0)

        def write(_db: object, _song: object, name: str, values: list[str]) -> None:
            stored[name] = list(values)

        def write_batch(_db: object, entries: list[dict]) -> None:
            stored.update({entry["name"]: list(entry["values"]) for entry in entries})

        with (
            patch("nomarr.facades.tagging.curation.set_song_tags", side_effect=write),
            patch("nomarr.facades.tagging.curation.set_song_tags_batch", side_effect=write_batch),
            patch("nomarr.facades.tagging.curation.transition_song_state"),
        ):
            service.update_song_tags(_token(1), *edit, keep_other=keep_other)

        assert (stored["artist"], stored["artists"]) == expected


class TestCurationQueuesBeforeItChanges:
    """A failed tag change may leave an extra pending write, never an unwritten change."""

    @pytest.mark.spec("20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file")
    @pytest.mark.proves("it is queued before a curation change lands")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_remove_and_add_queue_the_songs_before_the_tag_change(self) -> None:
        """When the tag change raises, the songs are already queued for rewrite."""
        service = _make_service()
        _stub_song_lookup(service)
        tag = TagRef(name="genre", value="Rock", namespace="default")
        _present(service, tag)
        song = _song_identity(10)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={song: (SongTagAssignment(name="genre", value="Rock"),)}
        )
        service.db.library.delete_unused_tags = MagicMock()
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch", side_effect=RuntimeError("db down")),
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
            pytest.raises(RuntimeError),
        ):
            service.remove_tag(tag, [_token(10)])
        transition.assert_any_call(service.db, [song], STATE_WRITTEN, STATE_NOT_WRITTEN)

        other = TagRef(name="genre", value="Jazz", namespace="default")
        service.db.library.get_tag = MagicMock(return_value=None)
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags_batch", side_effect=RuntimeError("db down")),
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
            pytest.raises(RuntimeError),
        ):
            service.add_tag(other, [_token(10)])
        transition.assert_any_call(service.db, [song], STATE_WRITTEN, STATE_NOT_WRITTEN)

    @pytest.mark.spec("20261221-101950-a-write-changes-only-what-differs")
    @pytest.mark.proves("an unchanged song is not marked for rewriting")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_split_queues_only_songs_that_carry_the_value(self) -> None:
        """A requested song without the source value is not queued for a file rewrite."""
        service = _make_service()
        _stub_song_lookup(service)
        source = TagRef(name="genre", value="genre", namespace="default")
        _present(service, source)
        service.db.library.list_song_tags_for_songs = MagicMock(
            return_value={
                _song_identity(10): (SongTagAssignment(name="genre", value="genre"),),
                _song_identity(20): (SongTagAssignment(name="genre", value="other"),),
            }
        )
        service.db.library.ensure_tag = MagicMock(return_value=TagRef(name="genre", value="rock", namespace="default"))
        with (
            patch(
                "nomarr.facades.tagging.curation.relink_tag_edges",
                return_value=RelinkResult(moved=1, skipped=0, source_orphaned=0),
            ),
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
        ):
            service.split_tag(source, [_token(10), _token(20)], "rock")

        assert transition.call_args.args[1] == [_song_identity(10)]

    @pytest.mark.spec("20261221-101950-a-write-changes-only-what-differs")
    @pytest.mark.proves("an unchanged song is not marked for rewriting")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rename_to_the_same_value_queues_nothing(self) -> None:
        """Renaming a value to itself changes no song, so no file is queued."""
        service = _make_service()
        source = TagRef(name="genre", value="rock", namespace="default")
        _present(service, source)
        service.db.library.ensure_tag = MagicMock(return_value=source)
        with (
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
            patch("nomarr.facades.tagging.curation.relink_tag_edges", return_value=RelinkResult(0, 0, 0)),
        ):
            service.rename_tag(source, "rock")

        transition.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-write-changes-only-what-differs")
    @pytest.mark.proves("an unchanged song is not marked for rewriting")
    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("Multi-valued fields compare in order.")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_saving_a_song_with_unchanged_values_queues_and_writes_nothing(self) -> None:
        """An unchanged save neither rewrites the tags nor queues the file; a new order is a change."""
        service = _make_service()
        _stub_song_lookup(service)
        stored = (SongTagAssignment(name="genre", value="Rock"), SongTagAssignment(name="genre", value="Pop"))
        service.db.library.list_song_tags_for_songs = MagicMock(return_value={_song_identity(1): stored})
        service.db.library.get_tag = MagicMock(side_effect=lambda ref: ref)
        service.db.library.delete_unused_tags = MagicMock(return_value=0)
        service.db.library.list_tags_for_song = MagicMock(return_value=[])
        with (
            patch("nomarr.facades.tagging.curation.set_song_tags") as mock_set,
            patch("nomarr.facades.tagging.curation.transition_song_state") as transition,
        ):
            service.update_song_tags(_token(1), "genre", ["Rock", "Pop"])

            mock_set.assert_not_called()
            transition.assert_not_called()

            service.update_song_tags(_token(1), "genre", ["Pop", "Rock"])

        mock_set.assert_called_once_with(service.db, _song_identity(1), "genre", ["Pop", "Rock"])
        transition.assert_called()


@pytest.mark.unit
@pytest.mark.spec("20261225-230741-curate-offers-edits-only-to-the-tags-that-go-back-into-files")
@pytest.mark.proves("so Curate offers edits to these tags only")
@pytest.mark.parametrize("name", ["album_artist", "composer", "label", "year"])
def test_an_edit_to_a_tag_no_write_puts_into_the_file_is_refused(name: str) -> None:
    """It would count as written and never reach the file."""
    db = MagicMock()
    tag = TagRef(name=name, value="old", namespace="default")
    db.library.get_tag.return_value = tag
    service = _make_service(db=db)
    song = encode_song_locator(SongIdentity(library=_LIBRARY, normalized_path="music/1.flac"))
    edits = [
        lambda: service.rename_tag(tag, "new"),
        lambda: service.merge_tags([tag], TagRef(name=name, value="new", namespace="default")),
        lambda: service.split_tag(tag, [song], "new"),
        lambda: service.remove_tag(tag),
        lambda: service.add_tag(tag, [song]),
        lambda: service.update_song_tags(song, name, ["new"]),
    ]
    for edit in edits:
        with pytest.raises(ValueError, match="not written into files"):
            edit()
    db.library.ensure_tag.assert_not_called()
