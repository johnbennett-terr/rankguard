"""Fetch a URL and turn it into a PageSnapshot. Implemented in Phase 2."""

from __future__ import annotations

from rankguard.models import PageSnapshot


def capture(url: str) -> PageSnapshot:
    """GET `url` via httpx and parse it into a PageSnapshot.

    Stub for Phase 2 — needs snapshot.parser.parse_html first.
    """
    raise NotImplementedError
