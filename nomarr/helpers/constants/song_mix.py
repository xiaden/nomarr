"""Fixed bounds and tuning of song paths and song alchemy mixes."""

from __future__ import annotations

from nomarr.helpers.constants.navidrome_limits import STATIC_PLAYLIST_MAX_TRACKS

#: Songs in a song path when the request names no length.
SONG_PATH_DEFAULT_LENGTH = 25

#: Fewest songs a path can have: the start, one between, the end.
SONG_PATH_MIN_LENGTH = 3

#: Most songs a path or alchemy mix can have (what one static playlist export can hold).
SONG_MIX_MAX_LENGTH = STATIC_PLAYLIST_MAX_TRACKS

#: Nearest songs examined at each step of a path; the best unused one with the artist rule applied is taken.
SONG_PATH_CANDIDATES = 40

#: A path asks the vector index about every this-many-th step's target; the steps between draw their candidates
#: from the two nearest asked targets' results, ranked by their own target. It halves the index lookups, which
#: dominate a path's cost, for the same hop evenness (measured, see ``ml_song_path_comp``).
SONG_PATH_LOOKUP_STRIDE = 2

#: Rounds of smoothing a path gets after its first pick.
SONG_PATH_SMOOTHING_PASSES = 2

#: How much a smoothing round weighs a candidate's distance from its step's interpolated target against how
#: close its two hops come to the path's average hop (0 cares only about even hops, larger keeps the path on
#: the interpolated way). Measured on the real 46,500-song library: 0.5 cut the spread of hop lengths from
#: 0.385 to 0.155 while the songs stayed as near their targets as before.
SONG_PATH_TARGET_WEIGHT = 0.5

#: Songs in an alchemy mix when the request names no count.
SONG_ALCHEMY_DEFAULT_COUNT = 50

#: Most songs one alchemy request can add and, separately, subtract.
SONG_ALCHEMY_MAX_SEEDS = 20

#: Range of an alchemy weight (1 is an equal say); the default is 1.
SONG_ALCHEMY_MIN_WEIGHT = 0.1
SONG_ALCHEMY_MAX_WEIGHT = 10.0
SONG_ALCHEMY_DEFAULT_WEIGHT = 1.0

#: Alchemy asks the index for this many songs per song wanted, so duplicates, library copies
#: and the artist rule still leave enough.
SONG_ALCHEMY_POOL_FACTOR = 3

#: An alchemy target has cancelled out when its length is below this times the sum of all weights (added and
#: subtracted). Vectors are stored in half precision, whose unit roundoff is u = 2**-11 per component, so a stored
#: unit vector is off its source by at most u in length; the leftover of adding and subtracting encodes of one
#: recording is therefore at most u times the sum of the weights, about 4.9e-4. The tolerance is 8 u = 2**-8
#: (about 3.9e-3) of that sum, so storage error always counts as cancelled. Two different songs only fall under
#: it when their cosine is above 1 - 7.6e-6 (their unit vectors lie less than 3.9e-3 apart).
SONG_ALCHEMY_CANCEL_TOLERANCE = 2**-8

#: Two unit vectors whose sum is shorter than this are opposite: no single arc joins them (3.9e-3 radians
#: from opposite is far beyond float32 error in the arc angle, about 5e-4 radians there).
SONG_PATH_OPPOSITE_TOLERANCE = 2**-8
