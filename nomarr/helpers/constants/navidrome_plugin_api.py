"""Fixed limits of the Navidrome plugin API.

the plugin sends at most 200 plays, each played at least 3 times, ranked most played first; Nomarr validates
that and receives only what it uses. These are the plugin API's limits, not settings.
"""

from __future__ import annotations

#: Most plays one playlist/generate request may carry (the plugin's top plays).
PLAYLIST_TOP_PLAYS = 200

#: Fewest plays a track needs to be sent at all.
PLAYLIST_MIN_PLAY_COUNT = 3
