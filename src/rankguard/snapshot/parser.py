"""HTML -> structured PageSnapshot fields. Pure; no I/O (snapshotting does I/O)."""

from __future__ import annotations

import json

from selectolax.lexbor import LexborHTMLParser

from rankguard.models import HeadingNode, PageSnapshot, StructuredDataBlock
from rankguard.urls import to_path

_NON_VISIBLE_TAGS = {"script", "style", "noscript"}


def _header(headers: dict[str, str], name: str) -> str | None:
    name = name.lower()
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


def _text_content(node) -> str:
    return node.text(deep=True, separator=" ", strip=True) if node is not None else ""


def _parse_hreflang(tree) -> dict[str, str]:
    hreflang: dict[str, str] = {}
    for link in tree.css('link[rel="alternate"][hreflang]'):
        lang = link.attributes.get("hreflang")
        href = link.attributes.get("href")
        if lang and href:
            hreflang[lang] = href
    return hreflang


def _parse_headings(tree) -> list[HeadingNode]:
    headings: list[HeadingNode] = []
    for level in range(1, 7):
        for node in tree.css(f"h{level}"):
            headings.append(HeadingNode(level=level, text=_text_content(node)))
    return headings


def _parse_structured_data(tree) -> tuple[list[StructuredDataBlock], list[str]]:
    blocks: list[StructuredDataBlock] = []
    errors: list[str] = []
    for node in tree.css('script[type="application/ld+json"]'):
        raw_text = node.text(deep=True)
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON-LD: {exc}")
            continue
        schema_type = data.get("@type") if isinstance(data, dict) else None
        if isinstance(schema_type, list):
            schema_type = ", ".join(str(t) for t in schema_type)
        raw = data if isinstance(data, dict) else {}
        blocks.append(StructuredDataBlock(schema_type=schema_type, raw=raw))
    return blocks, errors


def _parse_internal_links(tree, url: str, known_hosts: set[str]) -> list[str]:
    seen: set[str] = set()
    links: list[str] = []
    for node in tree.css("a[href]"):
        href = node.attributes.get("href")
        path = to_path(href, known_hosts)
        if path is None or path in seen:
            continue
        seen.add(path)
        links.append(path)
    return links


MAIN_TEXT_MAX_CHARS = 12_000


def _visible_text(tree) -> tuple[int, str | None]:
    """(word count of the visible body text, visible text of <main> or body).

    The text is what the Phase 6 judge sees as page context; it is capped
    at MAIN_TEXT_MAX_CHARS so snapshots stay small.
    """
    body = tree.css_first("body")
    if body is None:
        return 0, None
    for tag in _NON_VISIBLE_TAGS:
        for node in body.css(tag):
            node.decompose()
    text = body.text(deep=True, separator=" ", strip=True)
    count = len([w for w in text.split() if w])
    main = body.css_first("main")
    main_text = main.text(deep=True, separator=" ", strip=True) if main is not None else text
    main_text = " ".join(main_text.split())[:MAIN_TEXT_MAX_CHARS]
    return count, (main_text or None)


def parse_page(
    html: str,
    headers: dict[str, str],
    status: int,
    url: str,
    known_hosts: set[str],
) -> PageSnapshot:
    """Parse one page's HTML + response headers into a PageSnapshot.

    Does not know about redirects — `capture.py` fills in `redirect_chain`
    and `final_url` from the actual HTTP exchange.
    """
    tree = LexborHTMLParser(html)

    title_node = tree.css_first("title")
    title = _text_content(title_node) if title_node is not None else None

    meta_description_node = tree.css_first('meta[name="description"]')
    meta_description = (
        meta_description_node.attributes.get("content")
        if meta_description_node is not None
        else None
    )

    canonical_node = tree.css_first('link[rel="canonical"]')
    canonical = canonical_node.attributes.get("href") if canonical_node is not None else None

    robots_meta_node = tree.css_first('meta[name="robots"]')
    robots_meta = (
        robots_meta_node.attributes.get("content") if robots_meta_node is not None else None
    )

    structured_data, structured_data_errors = _parse_structured_data(tree)

    path = to_path(url, known_hosts) or "/"
    word_count, main_text = _visible_text(tree)  # mutates tree: keep last

    return PageSnapshot(
        url=url,
        path=path,
        status_code=status,
        title=title,
        meta_description=meta_description,
        canonical=canonical,
        robots_meta=robots_meta,
        x_robots_tag=_header(headers, "x-robots-tag"),
        headings=_parse_headings(tree),
        structured_data=structured_data,
        structured_data_errors=structured_data_errors,
        internal_links=_parse_internal_links(tree, url, known_hosts),
        hreflang=_parse_hreflang(tree),
        word_count_raw=word_count,
        main_text=main_text,
    )
