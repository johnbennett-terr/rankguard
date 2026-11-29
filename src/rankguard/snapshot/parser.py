"""HTML -> structured PageSnapshot fields. Implemented in Phase 2."""

from __future__ import annotations


def parse_html(html: str, *, url: str, status_code: int) -> dict:
    """Extract title, meta description, canonical, robots, headings,
    structured data, internal links, and hreflang from raw HTML.

    Stub for Phase 2 — real parsing (selectolax) lands with the first rule.
    """
    raise NotImplementedError
