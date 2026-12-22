"""Limits for fetching streaming-service playlists."""

DEEZER_HOST = "deezer.com"
"""Registered domain a Deezer short link may redirect within (the host itself or its subdomains)."""

DEEZER_MAX_REDIRECTS = 5
"""Redirect hops followed when resolving a Deezer short link."""

PLAYLIST_FETCH_TIMEOUT_S = 30
"""Timeout for one request to a streaming service."""
