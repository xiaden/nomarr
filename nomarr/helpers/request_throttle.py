"""Failure throttle for unauthenticated credential endpoints (login, plugin enrolment).

In-process and dependency-free. A client that fails ``limit`` times within ``window_s``
seconds is refused with HTTP 429 until its oldest failure leaves the window; successes
are not recorded. Clients are told apart by IP address. ``X-Forwarded-For`` is believed
only when the directly connected peer is a trusted proxy, listed in the
``NOMARR_TRUSTED_PROXIES`` environment variable (comma-separated addresses or CIDR
networks; empty by default, so the peer address is used).
"""

from __future__ import annotations

import ipaddress
import logging
import os
import threading
from collections import deque
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

from nomarr.helpers.time_helper import internal_s


def _monotonic_s() -> float:
    return float(internal_s().value)


logger = logging.getLogger(__name__)

TRUSTED_PROXIES_ENV = "NOMARR_TRUSTED_PROXIES"
_MAX_TRACKED_CLIENTS = 10_000
# Clients that arrive while the table is full of live offenders share this one entry,
# so a flood of new addresses is throttled together instead of escaping the limit.
_OVERFLOW_KEY = "overflow"
# One IPv6 subscriber normally holds a whole /64, so the prefix counts as one client.
_IPV6_CLIENT_PREFIX = 64

_IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def trusted_proxies(raw: str | None = None) -> list[_IPNetwork]:
    """Parse the trusted-proxy list (default: from the environment). Bad entries are logged and skipped."""
    text = os.environ.get(TRUSTED_PROXIES_ENV, "") if raw is None else raw
    networks: list[_IPNetwork] = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            logger.warning("[throttle] Ignoring invalid %s entry %r", TRUSTED_PROXIES_ENV, item)
    return networks


def _is_trusted(address: str, proxies: list[_IPNetwork]) -> bool:
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return False
    return any(ip in network for network in proxies)


def _address_key(address: str) -> str:
    """Normalise an address to its throttle key: IPv6 collapses to its /64 network."""
    ip = ipaddress.ip_address(address.strip())
    if isinstance(ip, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{ip}/{_IPV6_CLIENT_PREFIX}", strict=False).network_address)
    return str(ip)


def client_key(peer: str | None, forwarded_for: str | None, proxies: list[_IPNetwork]) -> str:
    """The address to throttle: the peer, or, behind trusted proxies, the nearest untrusted hop.

    ``X-Forwarded-For`` is read right to left: every hop that is itself a trusted proxy is
    skipped, and the first other address is the client. A header from an untrusted peer is ignored.
    """
    peer_address = peer or "unknown"
    try:
        peer_key = _address_key(peer_address)
    except ValueError:
        peer_key = peer_address
    if not forwarded_for or not _is_trusted(peer_address, proxies):
        return peer_key
    for hop in reversed([part.strip() for part in forwarded_for.split(",")]):
        if not hop:
            continue
        if _is_trusted(hop, proxies):
            continue
        try:
            return _address_key(hop)
        except ValueError:
            return peer_key  # garbage from a proxy: fall back rather than trust it
    return peer_key


class FailureThrottle:
    """Allow ``limit`` failures per ``window_s`` per client key."""

    def __init__(self, limit: int = 5, window_s: float = 60.0, clock: Callable[[], float] = _monotonic_s) -> None:
        self._limit = limit
        self._window = window_s
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        events = self._failures.get(key)
        if events is None:
            return deque()
        while events and events[0] <= now - self._window:
            events.popleft()
        if not events:
            del self._failures[key]
            return deque()
        return events

    def _slot(self, key: str, now: float) -> str:
        """The entry that counts this client: its own, or the shared one when the table is full."""
        if key in self._failures or len(self._failures) < _MAX_TRACKED_CLIENTS:
            return key
        for stale in [k for k in list(self._failures) if not self._recent(k, now)]:
            self._failures.pop(stale, None)
        return key if len(self._failures) < _MAX_TRACKED_CLIENTS else _OVERFLOW_KEY

    def retry_after(self, key: str) -> int:
        """Seconds the client must wait, or 0 when it may try."""
        with self._lock:
            now = self._clock()
            key = self._slot(key, now)
            events = self._recent(key, now)
            if len(events) < self._limit:
                return 0
            return max(1, int(events[0] + self._window - now) + 1)

    def record_failure(self, key: str) -> None:
        """Count one failed attempt."""
        with self._lock:
            now = self._clock()
            self._failures.setdefault(self._slot(key, now), deque()).append(now)
