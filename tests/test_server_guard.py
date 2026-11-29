"""Unit tests for server/guard.py's SSRF protections. No real network
calls: literal IP addresses never trigger a DNS lookup, and hostname
resolution is monkeypatched where it's exercised.
"""

import socket

import pytest

from rankguard.server import guard
from rankguard.server.guard import GuardError


@pytest.fixture(autouse=True)
def _no_allow_private(monkeypatch):
    """Every test starts with RANKGUARD_ALLOW_PRIVATE unset, regardless of
    the real environment, unless a test explicitly sets it."""
    monkeypatch.delenv("RANKGUARD_ALLOW_PRIVATE", raising=False)


def _fake_getaddrinfo(ip_strings):
    def fake(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ip_strings]

    return fake


# --- scheme and port -------------------------------------------------------


@pytest.mark.parametrize("url", ["http://example.com/", "https://example.com/"])
def test_allowed_schemes_pass(url):
    scheme, host, port = guard.validate_scheme_and_port(url)
    assert scheme in ("http", "https")
    assert host == "example.com"


@pytest.mark.parametrize("url", ["ftp://example.com/", "file:///etc/passwd", "gopher://x/"])
def test_disallowed_schemes_rejected(url):
    with pytest.raises(GuardError):
        guard.validate_scheme_and_port(url)


def test_missing_hostname_rejected():
    with pytest.raises(GuardError):
        guard.validate_scheme_and_port("http:///path")


def test_default_http_port_is_80():
    _, _, port = guard.validate_scheme_and_port("http://example.com/")
    assert port == 80


def test_default_https_port_is_443():
    _, _, port = guard.validate_scheme_and_port("https://example.com/")
    assert port == 443


def test_nonstandard_port_rejected_by_default():
    with pytest.raises(GuardError):
        guard.validate_scheme_and_port("http://example.com:8080/")


def test_nonstandard_port_allowed_with_allow_private(monkeypatch):
    monkeypatch.setenv("RANKGUARD_ALLOW_PRIVATE", "1")
    _, _, port = guard.validate_scheme_and_port("http://example.com:8080/")
    assert port == 8080


def test_allow_private_does_not_bypass_scheme_check(monkeypatch):
    monkeypatch.setenv("RANKGUARD_ALLOW_PRIVATE", "1")
    with pytest.raises(GuardError):
        guard.validate_scheme_and_port("ftp://example.com/")


# --- IP classification ------------------------------------------------------


@pytest.mark.parametrize(
    "ip_str",
    [
        "127.0.0.1",  # loopback
        "::1",  # IPv6 loopback
        "10.0.0.1",  # private 10/8
        "10.255.255.255",  # private 10/8 edge
        "172.16.0.1",  # private 172.16/12
        "172.31.255.255",  # private 172.16/12 edge
        "192.168.1.1",  # private 192.168/16
        "192.168.0.0",  # private 192.168/16 edge
        "169.254.169.254",  # cloud metadata address
        "169.254.1.1",  # generic link-local
        "224.0.0.1",  # multicast
        "fe80::1",  # IPv6 link-local
        "fc00::1",  # IPv6 unique-local (treated as private)
        "0.0.0.0",  # unspecified
        "::",  # IPv6 unspecified
    ],
)
def test_unsafe_ips_are_rejected(ip_str):
    import ipaddress

    assert guard.is_unsafe_ip(ipaddress.ip_address(ip_str)) is True


@pytest.mark.parametrize("ip_str", ["8.8.8.8", "1.1.1.1", "93.184.216.34", "2606:4700:4700::1111"])
def test_public_ips_are_not_rejected(ip_str):
    import ipaddress

    assert guard.is_unsafe_ip(ipaddress.ip_address(ip_str)) is False


# --- check_hop (DNS resolution + validation combined) -----------------------


def test_literal_private_ip_in_url_is_rejected():
    with pytest.raises(GuardError):
        guard.check_hop("http://127.0.0.1/")


def test_literal_public_ip_in_url_is_allowed():
    ip = guard.check_hop("http://93.184.216.34/")
    assert ip == "93.184.216.34"


def test_hostname_resolving_to_private_ip_is_rejected(monkeypatch):
    monkeypatch.setattr(guard.socket, "getaddrinfo", _fake_getaddrinfo(["10.0.0.5"]))
    with pytest.raises(GuardError):
        guard.check_hop("http://internal.example.com/")


def test_hostname_with_mixed_public_and_private_ips_is_rejected(monkeypatch):
    # if DNS returns both a public and a private address, reject outright
    # rather than racing on which one gets connected to.
    monkeypatch.setattr(
        guard.socket, "getaddrinfo", _fake_getaddrinfo(["93.184.216.34", "10.0.0.5"])
    )
    with pytest.raises(GuardError):
        guard.check_hop("http://sneaky.example.com/")


def test_hostname_resolving_to_public_ip_is_allowed(monkeypatch):
    monkeypatch.setattr(guard.socket, "getaddrinfo", _fake_getaddrinfo(["93.184.216.34"]))
    ip = guard.check_hop("http://public.example.com/")
    assert ip == "93.184.216.34"


def test_dns_resolution_failure_raises_guard_error(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(guard.socket, "getaddrinfo", fail)
    with pytest.raises(GuardError):
        guard.check_hop("http://does-not-exist.invalid/")


def test_redirect_to_private_ip_is_rejected_on_the_second_check(monkeypatch):
    # First hop: public. Simulates a redirect Location header pointing at
    # a private IP on the second hop -- the crawler must call check_hop
    # again for every redirect, not just the initial URL.
    monkeypatch.setattr(guard.socket, "getaddrinfo", _fake_getaddrinfo(["93.184.216.34"]))
    guard.check_hop("http://public.example.com/")  # first hop: fine

    monkeypatch.setattr(guard.socket, "getaddrinfo", _fake_getaddrinfo(["169.254.169.254"]))
    with pytest.raises(GuardError):
        guard.check_hop("http://public.example.com/redirected")  # second hop: rejected


def test_allow_private_bypasses_ip_checks(monkeypatch):
    monkeypatch.setenv("RANKGUARD_ALLOW_PRIVATE", "1")
    ip = guard.check_hop("http://127.0.0.1/")
    assert ip == "127.0.0.1"


# --- base/head domain pairing ------------------------------------------------


def test_same_domain_pair_is_allowed():
    guard.validate_pair("https://www.example.com/", "https://staging.example.com/")


def test_vercel_preview_pair_is_allowed():
    guard.validate_pair("https://example.com/", "https://my-app-git-pr-1.vercel.app/")


def test_netlify_preview_pair_is_allowed():
    guard.validate_pair("https://example.com/", "https://deploy-preview-1--site.netlify.app/")


def test_unrelated_domains_pair_is_rejected():
    with pytest.raises(GuardError):
        guard.validate_pair("https://example.com/", "https://totally-different.org/")


def test_pair_check_bypassed_by_allow_private(monkeypatch):
    monkeypatch.setenv("RANKGUARD_ALLOW_PRIVATE", "1")
    guard.validate_pair("http://localhost:3000/", "http://localhost:3001/")


def test_registrable_domain_extracts_last_two_labels():
    assert guard.registrable_domain("www.staging.example.com") == "example.com"
    assert guard.registrable_domain("example.com") == "example.com"


def test_is_preview_host_detects_known_suffixes():
    assert guard.is_preview_host("foo.pages.dev") is True
    assert guard.is_preview_host("foo.example.com") is False


# --- response size / page count limits --------------------------------------


def test_response_over_content_length_limit_rejected():
    with pytest.raises(GuardError):
        guard.check_response_size(content_length=guard.MAX_RESPONSE_BYTES + 1, bytes_read=0)


def test_response_over_actual_bytes_limit_rejected():
    with pytest.raises(GuardError):
        guard.check_response_size(content_length=None, bytes_read=guard.MAX_RESPONSE_BYTES + 1)


def test_response_within_limit_is_allowed():
    guard.check_response_size(content_length=1000, bytes_read=1000)


def test_too_many_pages_rejected():
    with pytest.raises(GuardError):
        guard.check_page_count(guard.MAX_PAGES_PER_SIDE + 1)


def test_page_count_within_limit_is_allowed():
    guard.check_page_count(guard.MAX_PAGES_PER_SIDE)
