"""Fixed bounds of the analytics views."""

from __future__ import annotations

#: Dominant vibes returned: the moods with the highest summed counts.
DOMINANT_VIBES_TOP = 5

#: Most tag specifications on one axis of a tag co-occurrence matrix (keeps the grid bounded).
TAG_MATRIX_MAX_AXIS_SPECS = 16

#: Genres listed by default in a genre distribution.
GENRE_DISTRIBUTION_DEFAULT_LIMIT = 20
