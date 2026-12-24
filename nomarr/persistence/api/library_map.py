"""Library map persistence sub-facade (``db.ml.library_map``): stored layouts and points, by song locator."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy as np

    from nomarr.helpers.dataclasses.library_map_dataclass import (
        LayoutCounts,
        LayoutPoints,
        LayoutRecord,
        PendingVectors,
    )
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.database.library_map_repo import LibraryMapRepo


class LibraryMapDb:
    """Intent methods for the library map's cache tables."""

    def __init__(self, repo: LibraryMapRepo) -> None:
        self._repo = repo

    def get_layout(self, backbone: str) -> LayoutRecord | None:
        """The stored layout of *backbone*, or ``None`` if none was built."""
        return self._repo.get_layout(backbone)

    def get_basis(self, backbone: str) -> bytes | None:
        """What the layout's algorithm needs to place new songs (megabytes), or ``None`` if no layout was built."""
        return self._repo.get_basis(backbone)

    def stamp(self, backbone: str) -> tuple[int, int] | None:
        """``(revision, points)``: changes whenever the layout's set of points changes; ``None`` if no layout."""
        return self._repo.stamp(backbone)

    def counts(self, backbone: str) -> LayoutCounts:
        """Points stored for *backbone* and cold vectors with no point yet."""
        return self._repo.counts(backbone)

    def list_points(self, backbone: str) -> LayoutPoints:
        """Every point in library-UUID, path order (the order ``db.ml.list_cold_vectors`` uses), with its revision."""
        return self._repo.list_points(backbone)

    def pending_vectors(self, backbone: str, limit: int) -> PendingVectors:
        """Up to *limit* cold vectors that have no point yet."""
        return self._repo.pending_vectors(backbone, limit)

    def replace_layout(
        self, record: LayoutRecord, basis: bytes, songs: Sequence[SongIdentity], coordinates: np.ndarray
    ) -> LayoutRecord:
        """Store a freshly built layout and its points, replacing the old one in one transaction."""
        return self._repo.replace_layout(record, basis, songs, coordinates)

    def add_points(
        self,
        backbone: str,
        songs: Sequence[SongIdentity],
        coordinates: np.ndarray,
        *,
        vector_count: int,
        vector_updated_ms: int,
    ) -> int:
        """Place songs on the existing layout without moving any point; returns how many were added."""
        return self._repo.add_points(
            backbone, songs, coordinates, vector_count=vector_count, vector_updated_ms=vector_updated_ms
        )

    def discard(self) -> None:
        """Drop every layout and point (the songs they describe are gone)."""
        self._repo.delete_layouts()
