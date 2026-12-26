"""Limits for fetching streaming-service playlists."""

DEEZER_HOST = "deezer.com"
"""Registered domain a Deezer short link may redirect within (the host itself or its subdomains)."""

DEEZER_MAX_REDIRECTS = 5
"""Redirect hops followed when resolving a Deezer short link."""

PLAYLIST_FETCH_TIMEOUT_S = 30
"""Timeout for one request to a streaming service."""

FUZZY_TITLE_WEIGHT = 0.7
"""Share of the title score in a fuzzy match; the title says more than the artist."""

FUZZY_ARTIST_WEIGHT = 0.3
"""Share of the artist score in a fuzzy match."""

FUZZY_FLOOR_MARGIN = 1.0
"""Points below the lowest title score that can still reach the ambiguity threshold, so rounding never drops a match."""
