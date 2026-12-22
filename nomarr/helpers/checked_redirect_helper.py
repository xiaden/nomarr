"""Follow HTTP redirects by hand, refusing any hop that leaves a fixed set of hosts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin, urlsplit

if TYPE_CHECKING:
    from collections.abc import Callable, Collection


class RedirectRefusedError(Exception):
    """A redirect left the allowed hosts, or there were too many of them."""


def is_https_on_hosts(url: str, hosts: Collection[str], *, subdomains: bool = False) -> bool:
    """Whether *url* is HTTPS on one of *hosts* (or their subdomains), with no credentials or port."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and parts.username is None
        and port is None
        and any(host == allowed or (subdomains and host.endswith(f".{allowed}")) for allowed in hosts)
    )


def get_within_hosts(
    get: Callable[..., Any],
    url: str,
    *,
    hosts: Collection[str],
    max_redirects: int,
    **kwargs: Any,
) -> Any:
    """GET *url* with ``get`` (a ``requests`` ``get``-like callable), following redirects one hop at a time.

    Every URL, the first included, must be HTTPS on one of *hosts* before it is fetched.
    ``kwargs`` (params, headers, timeout) go to the first request only; later hops use the
    redirect target as given. Raises ``RedirectRefusedError`` for a hop outside *hosts* or
    more than *max_redirects* hops; returns the first non-redirect response.
    """
    for hop in range(max_redirects + 1):
        if not is_https_on_hosts(url, hosts):
            raise RedirectRefusedError("Request or redirect outside the allowed hosts")
        options = kwargs if hop == 0 else {k: v for k, v in kwargs.items() if k != "params"}
        response = get(url, allow_redirects=False, **options)
        if not response.is_redirect:
            return response
        url = urljoin(url, response.headers["location"])
    raise RedirectRefusedError("Too many redirects")
