"""Fixed numbers of Navidrome matching, playlists, plugin enrolment and its Subsonic API."""

from __future__ import annotations

#: Two songs' durations count as the same when they differ by at most this many milliseconds
#: (descriptor matching tolerates rounding between the plugin's and the file's length).
DESCRIPTOR_DURATION_TOLERANCE_MS = 2000

#: Most tracks one static (M3U) playlist export may hold.
STATIC_PLAYLIST_MAX_TRACKS = 200

#: Genre playlists generated per run when nothing says otherwise.
GENRE_PLAYLISTS_DEFAULT = 5

#: Hard cap on genre playlists per run, whatever is asked for.
GENRE_PLAYLISTS_MAX = 25

#: Fewest search matches a genre needs before it gets a playlist.
GENRE_MIN_SONGS = 100

#: Places pushed back per song an artist already has in a playlist, as a share of the
#: playlist length (9 places in a 50-song list).
DEFAULT_ARTIST_REPEAT_STEP = 0.18

#: How long a Navidrome plugin enrolment code stays valid (single use), in seconds.
ENROLMENT_CODE_TTL_SECONDS = 900

#: Subsonic's error code for a signed-in account that may not do what was asked (here: it is no admin).
SUBSONIC_NOT_AUTHORIZED = 50
