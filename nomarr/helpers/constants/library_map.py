"""Bounds and policy of the library map (Explore): the 2-D layout of the whole library by sound.

"""

from __future__ import annotations

#: The layout algorithm used unless the power tools name another (a key of ``LAYOUT_ALGORITHMS``).
#: PCA is the first pass: it needs only numpy. UMAP or t-SNE would replace it behind the same interface.
DEFAULT_LAYOUT_ALGORITHM = "pca"

#: Songs needed before a layout is worth drawing (below this the map would be a handful of dots).
MIN_SONGS_FOR_MAP = 3

#: Share of the songs, at each end of each axis, whose coordinates are clipped to the edge of the
#: map so that a few outliers do not squash everyone else into the middle (0.5% per tail).
EDGE_CLIP_SHARE = 0.005

#: Largest share of the layout's songs that may be placed by projection, plus removed, since the
#: build before a full rebuild starts (10%): placement keeps new songs near their sound-alikes but
#: never moves the old points, so the layout drifts as the library changes.
LIBRARY_MAP_REBUILD_FRACTION = 0.10

#: Once a layout is fitted on this many songs, it is rebuilt at most every
#: ``LIBRARY_MAP_REBUILD_MIN_INTERVAL_S``: a first analysis grows a library by 10% many times over, and
#: each rebuild reads every vector. Smaller layouts rebuild freely (they are cheap and still unsettled).
LIBRARY_MAP_SETTLED_SONGS = 1000
LIBRARY_MAP_REBUILD_MIN_INTERVAL_S = 3600

#: Songs projected per placement step (one read, one write): a bounded unit so the placement can stop between steps.
PLACEMENT_BATCH = 2000

#: Rows per insert statement when a layout is stored.
POINT_WRITE_BATCH = 5000

#: Largest number of point indices one details request may name (hover asks for one, a mix for tens).
LIBRARY_MAP_DETAILS_MAX = 200

#: Quantisation of the map coordinates sent to the browser: unsigned 16-bit over the unit square.
COORDINATE_LEVELS = 65535

#: Moods listed for colouring: the most common ones, most common first.
MOODS_OFFERED = 40

#: Tier strength sent for mood colouring: 0 none, then loose < regular < strict (tiers are inclusive).
MOOD_TIER_STRENGTH = {"nom:mood-loose": 1, "nom:mood-regular": 2, "nom:mood-strict": 3}

#: The family name given to songs with no genre that falls into a family.
OTHER_FAMILY = "Other"

#: How long the server trusts its in-memory snapshot of the layout before asking the database
#: whether it changed (seconds).
SNAPSHOT_CHECK_SECONDS = 15.0

#: How often the map's colours look for changed genre and mood tags. The look reads every such tag
#: (2-6 s on 46,500 songs), so it runs in the background while the colours at hand are served.
COLOUR_CHECK_SECONDS = 60.0

#: Colour codes one byte holds: the genre families shown, plus one for "other".
MAP_MAX_FAMILY_CODES = 256

#: Components kept by the PCA layout beyond the two shown; the stored basis is [components, dims].
#: Only two are used for the map, so the basis stays small (2 x dims float32).
PCA_COMPONENTS = 2

#: Rows of the vectors multiplied at once while fitting or projecting (bounds float32 working memory).
PROJECTION_BLOCK = 4096
