"""Failed-login throttle and client identification (nomarr.helpers.request_throttle)."""

from __future__ import annotations

import ipaddress

import pytest

from nomarr.helpers.request_throttle import FailureThrottle, client_key, trusted_proxies

pytestmark = [pytest.mark.unit]


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# Spec: 5 failures per minute per client, then refused with a wait time until the window passes.
@pytest.mark.spec("20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at")
@pytest.mark.proves("refused with HTTP 429 after the configured number within the rolling time window")
def test_sixth_attempt_in_a_minute_is_refused_until_the_window_passes() -> None:
    clock = _Clock()
    throttle = FailureThrottle(limit=5, window_s=60.0, clock=clock)
    for _ in range(5):
        assert throttle.retry_after("1.2.3.4") == 0
        throttle.record_failure("1.2.3.4")
        clock.now += 1
    assert 0 < throttle.retry_after("1.2.3.4") <= 60
    assert throttle.retry_after("5.6.7.8") == 0  # another client is unaffected
    clock.now += 60
    assert throttle.retry_after("1.2.3.4") == 0


# Spec: with no trusted proxies configured the peer address is used and X-Forwarded-For is ignored.
@pytest.mark.spec("20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at")
@pytest.mark.proves("Client attribution uses the direct peer unless that peer is configured as a trusted proxy")
def test_forwarded_for_is_ignored_unless_the_peer_is_a_trusted_proxy() -> None:
    assert client_key("10.0.0.5", "9.9.9.9", []) == "10.0.0.5"
    proxies = trusted_proxies("172.18.0.0/16")
    assert client_key("203.0.113.7", "9.9.9.9", proxies) == "203.0.113.7"  # spoofing from outside
    assert client_key("172.18.0.2", "9.9.9.9", proxies) == "9.9.9.9"
    # a client-supplied leftmost entry cannot hide the real hop appended by the proxy
    assert client_key("172.18.0.2", "1.1.1.1, 9.9.9.9", proxies) == "9.9.9.9"
    assert client_key("172.18.0.2", "9.9.9.9, 172.18.0.3", proxies) == "9.9.9.9"
    assert client_key("172.18.0.2", "not-an-address", proxies) == "172.18.0.2"


# Spec: the trusted-proxy setting accepts addresses and networks and skips junk without failing.
@pytest.mark.spec("20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at")
@pytest.mark.proves("Invalid proxy configuration entries are ignored with a warning")
def test_trusted_proxies_parsing() -> None:
    nets = trusted_proxies("10.1.2.3, 192.168.0.0/24, junk, ")
    assert ipaddress.ip_address("10.1.2.3") in nets[0]
    assert len(nets) == 2
    assert trusted_proxies("") == []


# Spec: with two chained proxies (a tunnel in front of a reverse proxy) and both networks trusted,
# the client is the address the outer one put in X-Forwarded-For, and a spoofed leftmost entry does
# not change it.
@pytest.mark.spec("20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at")
@pytest.mark.proves("Client attribution uses the direct peer unless that peer is configured as a trusted proxy")
def test_two_trusted_proxy_hops_resolve_to_the_real_client() -> None:
    proxies = trusted_proxies("172.18.0.0/16,172.19.0.0/16")
    assert client_key("172.18.0.51", "203.0.113.9, 172.19.0.3", proxies) == "203.0.113.9"
    assert client_key("172.18.0.51", "203.0.113.9", proxies) == "203.0.113.9"
    assert client_key("172.18.0.51", "6.6.6.6, 203.0.113.9, 172.19.0.3", proxies) == "203.0.113.9"


_THROTTLE_SPEC = "20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa"


@pytest.mark.spec("20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling")
@pytest.mark.proves("All addresses of one IPv6 /64 network count as one client.")
def test_addresses_of_one_ipv6_network_count_as_one_client() -> None:
    """A client holding a whole /64 must not get a fresh allowance for every address."""
    first = client_key("2001:db8:1:2::1", None, [])
    second = client_key("2001:db8:1:2:ffff::9", None, [])
    other_network = client_key("2001:db8:1:3::1", None, [])
    assert first == second
    assert first != other_network
    assert client_key("203.0.113.9", None, []) == "203.0.113.9"


@pytest.mark.spec(_THROTTLE_SPEC)
@pytest.mark.proves("the memory used for counting is bounded")
def test_a_full_table_still_throttles_and_expired_entries_are_swept(monkeypatch) -> None:
    """When the table is full, an expired entry is swept without error; live offenders still throttle newcomers."""
    monkeypatch.setattr("nomarr.helpers.request_throttle._MAX_TRACKED_CLIENTS", 3)
    clock = _Clock()
    throttle = FailureThrottle(limit=2, window_s=60.0, clock=clock)
    for key in ("a", "b", "c"):
        throttle.record_failure(key)
    clock.now += 100  # all three have expired
    throttle.record_failure("d")  # sweeps the stale entries; must not raise
    assert throttle.retry_after("d") == 0

    for key in ("e", "f", "g"):
        throttle.record_failure(key)
        throttle.record_failure(key)
    # Table full of live offenders: newcomers share one entry rather than going uncounted.
    for key in ("new1", "new2"):
        throttle.record_failure(key)
    assert throttle.retry_after("new3") > 0
