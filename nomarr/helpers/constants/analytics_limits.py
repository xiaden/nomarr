"""Fixed bounds of the analytics views."""

from __future__ import annotations

#: Most tag specifications on one axis of a tag co-occurrence matrix (keeps the grid bounded). It must hold
#: every mood label the heads produce (22 in 2026-12), so Research -> Moods by tag can show all of them.
TAG_MATRIX_MAX_AXIS_SPECS = 32

#: Genres listed by default in a genre distribution.
GENRE_DISTRIBUTION_DEFAULT_LIMIT = 20
