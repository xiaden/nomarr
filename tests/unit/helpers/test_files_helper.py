"""Unit tests for files_helper.py — security-critical path validation."""

from __future__ import annotations

import errno
from typing import TYPE_CHECKING

import pytest

from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.files_helper import (
    AUDIO_EXTENSIONS,
    is_audio_file,
    resolve_library_path,
)

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.unit]


# ---------------------------------------------------------------------------
# is_audio_file
# ---------------------------------------------------------------------------


class TestIsAudioFile:
    """Tests for ``is_audio_file``."""

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    def test_returns_true_for_supported_extensions(self):
        """Supported audio extensions return True."""
        for ext in AUDIO_EXTENSIONS:
            assert is_audio_file(f"song{ext}") is True

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    def test_returns_false_for_unsupported_extensions(self):
        """Unsupported extensions return False."""
        assert is_audio_file("song.txt") is False
        assert is_audio_file("song.pdf") is False
        assert is_audio_file("song") is False

    @pytest.mark.spec("20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension")
    def test_is_case_insensitive(self):
        """Extension check is case-insensitive."""
        assert is_audio_file("song.MP3") is True
        assert is_audio_file("song.FlAc") is True


# ---------------------------------------------------------------------------
# collect_audio_files
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# resolve_library_path
# ---------------------------------------------------------------------------


class TestResolveLibraryPath:
    """Tests for ``resolve_library_path`` — the core security validation function."""

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_resolves_valid_relative_path(self, tmp_path: Path):
        """A valid relative path within the library root is resolved correctly."""
        sub = tmp_path / "sub"
        sub.mkdir()
        f = sub / "song.mp3"
        f.touch()
        result = resolve_library_path(library_root=tmp_path, user_path="sub/song.mp3")
        assert result == f.resolve()

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_resolves_unicode_path(self, tmp_path: Path):
        """Unicode / kanji paths within the library root are resolved."""
        sub = tmp_path / "アーティスト"
        sub.mkdir()
        f = sub / "曲.mp3"
        f.touch()
        result = resolve_library_path(library_root=tmp_path, user_path="アーティスト/曲.mp3")
        assert result == f.resolve()

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_rejects_absolute_user_path(self, tmp_path: Path):
        """Absolute user paths are rejected."""
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="/etc/passwd")

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_rejects_parent_directory_traversal(self, tmp_path: Path):
        """Parent directory traversal ('..') is rejected."""
        sub = tmp_path / "sub"
        sub.mkdir()
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=sub, user_path="../outside")

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_rejects_double_dot_traversal(self, tmp_path: Path):
        """Paths containing '..' as a component are rejected."""
        sub = tmp_path / "sub"
        sub.mkdir()
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=sub, user_path="../../etc/passwd")

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_rejects_nul_byte_in_path(self, tmp_path: Path):
        """NUL bytes in user path are rejected."""
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="valid\x00hidden")

    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_raises_when_library_root_is_empty(self):
        """Empty library root raises ValueError."""
        with pytest.raises(ValueError, match="Library root not configured"):
            resolve_library_path(library_root="", user_path="song.mp3")

    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_raises_when_path_does_not_exist_and_must_exist_is_true(self, tmp_path: Path):
        """When must_exist=True, non-existent paths raise ValueError."""
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="nonexistent.mp3", must_exist=True)

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_allows_nonexistent_path_when_must_exist_is_false(self, tmp_path: Path):
        """When must_exist=False, non-existent paths are resolved without error."""
        result = resolve_library_path(library_root=tmp_path, user_path="nonexistent.mp3", must_exist=False)
        assert result == (tmp_path / "nonexistent.mp3").resolve()
        # Resolve with strict=False because the file does not exist
        tmp_path.resolve(strict=True)
        result.resolve(strict=False)  # will fail; let me reconsider

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    def test_validates_file_type_when_must_be_file_true(self, tmp_path: Path):
        """When must_be_file=True, directories are rejected."""
        sub = tmp_path / "sub"
        sub.mkdir()
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="sub", must_be_file=True)

    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_validates_directory_type_when_must_be_file_false(self, tmp_path: Path):
        """When must_be_file=False, files are rejected."""
        f = tmp_path / "song.mp3"
        f.touch()
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="song.mp3", must_be_file=False)

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_resolves_symlink_within_boundary(self, tmp_path: Path):
        """Symlinks that point within the library root are allowed."""
        sub = tmp_path / "sub"
        sub.mkdir()
        real_file = sub / "real.mp3"
        real_file.touch()
        link = tmp_path / "link.mp3"
        link.symlink_to(real_file)
        result = resolve_library_path(library_root=tmp_path, user_path="link.mp3")
        assert result == real_file.resolve()

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_rejects_symlink_outside_boundary(self, tmp_path: Path):
        """Symlinks that point outside the library root are rejected."""
        outside = tmp_path.parent / "outside.mp3"
        outside.touch()
        try:
            link = tmp_path / "escape.mp3"
            link.symlink_to(outside)
            with pytest.raises(ValueError, match="Access denied"):
                resolve_library_path(library_root=tmp_path, user_path="escape.mp3")
        finally:
            outside.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# validate_library_path
# ---------------------------------------------------------------------------


class TestResolveLibraryPathTypedFailure:
    """Part-B migration: ``resolve_library_path`` raises a typed ``FilesystemError``.

    ``FilesystemError`` remains a ``ValueError`` (A-B1) so existing ``except ValueError``
    callers stay valid, while the structured ``.fact`` preserves the failure kind.
    """

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_resolve_library_path_missing_file_raises_filesystem_error_with_fact(self, tmp_path: Path):
        """A missing file is an ``unconfirmed_missing`` fact, not a bool preflight."""
        with pytest.raises(ValueError) as exc_info:
            resolve_library_path(library_root=tmp_path, user_path="missing.mp3", must_exist=True)

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.presence == "unknown"
        assert error.fact.kind == "unconfirmed_missing"

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_resolve_library_path_symlink_loop_reports_invalid_path(self, tmp_path: Path):
        """``Path.resolve()``'s ``RuntimeError`` normalises to an ``invalid_path`` fact."""
        loop = tmp_path / "loop.mp3"
        loop.symlink_to(loop)

        with pytest.raises(ValueError) as exc_info:
            resolve_library_path(library_root=tmp_path, user_path="loop.mp3", must_exist=True)

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.kind == "invalid_path"

    @pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
    @pytest.mark.spec("20261221-061019-the-authenticated-filesystem-browser-is-read-only-and-confined-to-the-co")
    def test_resolve_library_path_outside_root_is_denied(self, tmp_path: Path):
        """Structural rejection keeps the ``ValueError``/``Access denied`` contract."""
        with pytest.raises(ValueError, match="Access denied"):
            resolve_library_path(library_root=tmp_path, user_path="/etc/passwd")

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_resolve_library_path_base_root_symlink_loop_reports_invalid_path(self, tmp_path: Path):
        """The base-root canonicalisation failure is classified, not the candidate's."""
        loop = tmp_path / "loop"
        loop.symlink_to(loop, target_is_directory=True)

        with pytest.raises(ValueError) as exc_info:
            resolve_library_path(library_root=loop, user_path="song.mp3", must_exist=True)

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.kind == "invalid_path"

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    def test_resolve_library_path_absent_required_file_raises_presence_fact(self, tmp_path: Path):
        """``must_exist=False`` + ``must_be_file=True`` on an absent path raises the presence fact.

        This is the only route to the presence-probe raise: with ``must_exist=True`` the
        strict canonicalisation fails first. The fact is ``unknown``/``unconfirmed_missing``
        (never ``absent``): a bare ``ENOENT`` does not authorize absence (Part-A contract).
        """
        with pytest.raises(FilesystemError) as exc_info:
            resolve_library_path(
                library_root=tmp_path,
                user_path="missing.mp3",
                must_exist=False,
                must_be_file=True,
            )

        fact = exc_info.value.fact
        assert fact.presence == "unknown"
        assert fact.kind == "unconfirmed_missing"
        assert fact.errno == errno.ENOENT
