"""Unit tests for rankguard.urls.to_path."""

import pytest

from rankguard.urls import to_path

KNOWN_HOSTS = {"localhost:3000", "localhost:3001", "fixture.rankguard.dev"}


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://fixture.rankguard.dev/about", "/about"),
        ("http://localhost:3000/about", "/about"),
        ("http://localhost:3001/about", "/about"),
        ("https://example.com/about", None),
        ("https://evil.example/", None),
        ("/about", "/about"),
        ("about", "/about"),
        ("https://fixture.rankguard.dev/about/", "/about"),
        ("https://fixture.rankguard.dev/", "/"),
        ("https://fixture.rankguard.dev", "/"),
        ("https://fixture.rankguard.dev/search?q=widget", "/search?q=widget"),
        ("https://fixture.rankguard.dev/about#team", "/about"),
        ("https://fixture.rankguard.dev/about?x=1#frag", "/about?x=1"),
        ("https://FIXTURE.RANKGUARD.DEV/about", "/about"),
        ("//fixture.rankguard.dev/about", "/about"),
        ("https://fixture.rankguard.dev/about//", "/about"),
        ("https://fixture.rankguard.dev/?a=1", "/?a=1"),
        ("", None),
        (None, None),
        ("https://fixture.rankguard.dev/products/widget-a", "/products/widget-a"),
        ("https://fixture.rankguard.dev/products/widget-a/", "/products/widget-a"),
    ],
)
def test_to_path(url, expected):
    assert to_path(url, KNOWN_HOSTS) == expected
