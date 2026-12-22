"""Limits for fetching genre descriptions from Wikidata and Wikipedia."""

WIKI_HOSTS = ("www.wikidata.org", "en.wikipedia.org")
"""The only hosts a genre-description lookup, or any redirect it meets, may reach."""

WIKI_MAX_REDIRECTS = 3
"""Redirect hops followed for one Wikidata or Wikipedia request."""
