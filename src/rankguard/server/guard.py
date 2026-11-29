"""SSRF protections for the playground, which fetches user-supplied URLs.

Every URL (the initial request AND every redirect hop) must pass
`check_hop` before anything connects to it. `check_hop` resolves DNS,
rejects any resolved address that's loopback/private/link-local
(including the 169.254.169.254 cloud-metadata address)/multicast/
reserved/unspecified, and returns the resolved IP to pin for the actual
connection — so validation and connection use the same address and there
is no window for a DNS answer to change between the two (DNS rebinding).

`RANKGUARD_ALLOW_PRIVATE=1` disables the IP/port restrictions for local
dev (e.g. testing against a fixture server on localhost). It does not
disable scheme validation or the base/head domain-pairing check.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {80, 443}

# Common preview-deployment hosts that legitimately don't share a
# registrable domain with the production site they're previewing.
PREVIEW_HOST_SUFFIXES = (".vercel.app", ".netlify.app", ".pages.dev")

MAX_PAGES_PER_SIDE = 25
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
PER_REQUEST_TIMEOUT_S = 10.0
TOTAL_JOB_TIMEOUT_S = 45.0

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


class GuardError(Exception):
    """A URL or job failed SSRF/limit validation. Message is safe to show the user."""


def allow_private() -> bool:
    return os.environ.get("RANKGUARD_ALLOW_PRIVATE") == "1"


def is_unsafe_ip(ip: IPAddress) -> bool:
    """True for loopback/private/link-local/multicast/reserved/unspecified,
    IPv4 or IPv6 (covers 127.0.0.1, ::1, 10/8, 172.16/12, 192.168/16,
    169.254.0.0/16 including 169.254.169.254, fc00::/7, fe80::/10, etc.).
    """
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_scheme_and_port(url: str) -> tuple[str, str, int]:
    """Returns (scheme, hostname, port). Raises GuardError on violation."""
    parts = urlsplit(url)
    if parts.scheme not in ALLOWED_SCHEMES:
        raise GuardError(f"URL scheme must be http or https, got {parts.scheme!r}")
    if not parts.hostname:
        raise GuardError("URL has no hostname")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in ALLOWED_PORTS and not allow_private():
        raise GuardError(f"Port {port} is not allowed")
    return parts.scheme, parts.hostname, port


def resolve_ips(hostname: str) -> list[IPAddress]:
    """Resolve hostname to every IP address DNS returns for it (checking
    all of them, not just the first, closes off a multi-A-record trick
    where one address is public and another is private).
    """
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise GuardError(f"Could not resolve host {hostname!r}") from exc
    ips: list[IPAddress] = []
    for info in infos:
        ip_str = info[4][0]
        ip = ipaddress.ip_address(ip_str)
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise GuardError(f"No addresses found for host {hostname!r}")
    return ips


def check_hop(url: str) -> str:
    """Validate one URL — the initial request or a redirect hop — and
    return the resolved IP address (as a string) to pin the connection to.
    Raises GuardError if the URL or any of its resolved addresses is
    disallowed.
    """
    _scheme, hostname, _port = validate_scheme_and_port(url)
    ips = resolve_ips(hostname)
    if not allow_private():
        for ip in ips:
            if is_unsafe_ip(ip):
                raise GuardError(f"Host {hostname!r} resolves to a disallowed address ({ip})")
    return str(ips[0])


def registrable_domain(hostname: str) -> str:
    """Last two labels of a hostname. Not a real public-suffix-list
    lookup (that needs a maintained external list) — good enough to tell
    "foo.example.com" and "bar.example.com" apart from "example.org".
    """
    labels = hostname.lower().split(".")
    return ".".join(labels[-2:]) if len(labels) >= 2 else hostname.lower()


def is_preview_host(hostname: str) -> bool:
    hostname = hostname.lower()
    return any(hostname.endswith(suffix) for suffix in PREVIEW_HOST_SUFFIXES)


def validate_pair(base_url: str, head_url: str) -> None:
    """base and head must share a registrable domain, or at least one must
    be a recognized preview-deployment host."""
    if allow_private():
        return
    base_host = urlsplit(base_url).hostname or ""
    head_host = urlsplit(head_url).hostname or ""
    if registrable_domain(base_host) == registrable_domain(head_host):
        return
    if is_preview_host(base_host) or is_preview_host(head_host):
        return
    raise GuardError(
        "base and head URLs must share a domain, or one must be a known preview host "
        "(*.vercel.app, *.netlify.app, *.pages.dev)"
    )


def check_response_size(content_length: int | None, bytes_read: int) -> None:
    if content_length is not None and content_length > MAX_RESPONSE_BYTES:
        raise GuardError(f"Response exceeds the {MAX_RESPONSE_BYTES}-byte limit")
    if bytes_read > MAX_RESPONSE_BYTES:
        raise GuardError(f"Response exceeds the {MAX_RESPONSE_BYTES}-byte limit")


def check_page_count(count: int) -> None:
    if count > MAX_PAGES_PER_SIDE:
        raise GuardError(f"Exceeded the {MAX_PAGES_PER_SIDE}-page-per-side limit")
