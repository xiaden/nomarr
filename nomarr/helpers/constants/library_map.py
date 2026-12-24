"""Bounds and policy of the library map (Explore): the layouts of the whole library by sound, flat and in 3-D.

"""

from __future__ import annotations

#: The layout algorithm used unless the power tools name another (a key of ``LAYOUT_ALGORITHMS``). UMAP with
#: 50 neighbours, started from the PCA plane, sound only (no moods), drew the clearest picture of a whole
#: library among the methods compared.
DEFAULT_LAYOUT_ALGORITHM = "umap"

#: Songs needed before a layout is worth drawing (below this the map would be a handful of dots).
MIN_SONGS_FOR_MAP = 3

#: Share of the songs, at each end of each axis, whose coordinates are clipped to the edge of the map so that a
#: few outliers do not squash everyone else into the middle. Measured on 46,500 songs: 0.05% per tail pulls 87
#: songs to the edge, and the rest spreads over 17.6 units instead of being drawn on a map 23 units wide.
EDGE_CLIP_SHARE = 0.0005

#: The map in space is a ball of ``SPACE_BALL_RADIUS`` (a quarter of the unit cube) round the middle, holding
#: this share of the songs; its centre is the middle of the songs without this share at each end of each axis.
SPACE_BALL_RADIUS = 0.25
SPACE_BALL_SHARE = 0.985
SPACE_CENTRE_CLIP = 0.01

#: The moods a song's strongest one is chosen from: the label and the model whose score tag is read. A song's
#: strongest mood is the one where it ranks highest in the library, so that a mood whose scores run high does
#: not take every song. Measured on 46,668 songs: 8,900 to 10,100 each, and 67% of the songs closest by sound
#: share it.
MAP_MOODS = (
    ("Happy", "mood_happy-msd-musicnn-1"),
    ("Party-like", "mood_party-msd-musicnn-1"),
    ("Aggressive", "mood_aggressive-msd-musicnn-1"),
    ("Sad", "mood_sad-msd-musicnn-1"),
    ("Relaxed", "mood_relaxed-msd-musicnn-1"),
)

#: The code of a song with no score for any of ``MAP_MOODS``.
NO_MOOD_CODE = 255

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

#: Rows of the vectors multiplied at once while fitting or projecting (bounds float32 working memory).
PROJECTION_BLOCK = 4096

#: Closest songs each song is joined to, itself not counted ("50 neighbours" in UMAP's terms counts it).
UMAP_NEIGHBOURS = 49

#: Rounds of pulling and pushing, and how many moves each round is cut into. More moves per round follow the
#: published one-pair-at-a-time method more closely and take longer; 4 matched umap-learn's result.
UMAP_EPOCHS = 200
UMAP_STEPS_PER_EPOCH = 4

#: Random songs each song is pushed away from every time it is pulled to a neighbour (umap-learn's default).
UMAP_PUSHES_PER_PULL = 5

#: UMAP's distance curve 1 / (1 + a * d^(2b)) for min_dist 0.1 and spread 1 (umap-learn's defaults).
UMAP_CURVE_A = 1.5769434602
UMAP_CURVE_B = 0.8950608779

#: Largest move of one pair along one axis before the step size is applied (umap-learn's value).
UMAP_GRADIENT_CLIP = 4.0

#: The start: the PCA plane stretched to this many units, plus noise (umap-learn's values).
UMAP_START_SPAN = 10.0
UMAP_START_NOISE = 1e-4

#: Fixed, so rebuilding an unchanged library draws the same map.
UMAP_SEED = 0

#: Principal axes kept to find a new song's closest fitted song. Measured: 64 axes keep 23.5% of a placed song's
#: ten closest songs next to it, all axes 23.6%, a full redraw 24.0%. At 16-bit floats that is 128 bytes a song.
UMAP_PLACEMENT_AXES = 64

#: New songs compared with every fitted song at once (512 x 46,500 float32 is 95 MB).
UMAP_PLACEMENT_BLOCK = 512

#: How far a placed song leans from its closest match, in map units per unit of difference between the two. A map
#: is about 17 units wide, so a lean is around a thousandth of it.
UMAP_PLACEMENT_LEAN = 0.1
