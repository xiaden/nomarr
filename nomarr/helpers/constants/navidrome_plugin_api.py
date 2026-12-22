"""Fixed limits of the Navidrome plugin API.

The Navidrome plugin sends at most 200 plays, ranked most played first, whatever their count. Nomarr builds
the taste profile from all of them and counts every one as already played. This is the plugin API's limit, not
a setting.
"""

from __future__ import annotations

#: Most plays one playlist/generate request may carry (the plugin's top plays).
PLAYLIST_TOP_PLAYS = 200
