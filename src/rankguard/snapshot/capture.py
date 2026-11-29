"""Fetch a site and turn it into a SiteSnapshot. Does I/O: httpx, optional Playwright."""

from __future__ import annotations

import asyncio
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from rankguard.models import PageSnapshot, SiteSnapshot
from rankguard.snapshot.parser import parse_page
from rankguard.urls import to_path

PRODUCTION_DOMAIN = "fixture.rankguard.dev"
MAX_REDIRECT_HOPS = 5
MAX_CRAWL_DEPTH = 3
MAX_CRAWL_PAGES = 200
DEFAULT_CONCURRENCY = 8


def known_hosts_for(base_url: str) -> set[str]:
    return {urlsplit(base_url).netloc, PRODUCTION_DOMAIN}


async def _fetch_with_redirects(
    client: httpx.AsyncClient, url: str, max_hops: int = MAX_REDIRECT_HOPS
) -> tuple[httpx.Response, list[tuple[int, str]], str]:
    """GET `url`, following redirects manually so each hop is recorded.

    Returns (final_response, redirect_chain, final_url). `redirect_chain` is
    empty if the first request already wasn't a redirect.
    """
    chain: list[tuple[int, str]] = []
    current = url
    response: httpx.Response | None = None
    for _ in range(max_hops + 1):
        response = await client.get(current, follow_redirects=False)
        if response.is_redirect:
            location = response.headers.get("location", "")
            next_url = urljoin(current, location)
            chain.append((response.status_code, next_url))
            current = next_url
            continue
        break
    assert response is not None
    return response, chain, current


async def capture_page(client: httpx.AsyncClient, url: str, known_hosts: set[str]) -> PageSnapshot:
    """Fetch one URL (following redirects) and parse it into a PageSnapshot."""
    response, chain, final_url = await _fetch_with_redirects(client, url)
    html = response.text if response.content else ""
    page = parse_page(
        html,
        headers=dict(response.headers),
        status=response.status_code,
        url=url,
        known_hosts=known_hosts,
    )
    if chain:
        page.status_code = chain[0][0]
        page.final_url = final_url
        page.redirect_chain = chain
    return page


async def _fetch_text(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        response = await client.get(url, follow_redirects=True)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    return response.text


async def fetch_robots_txt(client: httpx.AsyncClient, base_url: str) -> str | None:
    return await _fetch_text(client, urljoin(base_url, "/robots.txt"))


async def fetch_sitemap_paths(
    client: httpx.AsyncClient, base_url: str, known_hosts: set[str]
) -> set[str]:
    text = await _fetch_text(client, urljoin(base_url, "/sitemap.xml"))
    if not text:
        return set()
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return set()
    paths: set[str] = set()
    for node in root.iter():
        if node.tag.endswith("loc") and node.text:
            path = to_path(node.text.strip(), known_hosts)
            if path:
                paths.add(path)
    return paths


async def _bfs_crawl(
    client: httpx.AsyncClient,
    base_url: str,
    known_hosts: set[str],
    semaphore: asyncio.Semaphore,
    depth: int = MAX_CRAWL_DEPTH,
    max_pages: int = MAX_CRAWL_PAGES,
) -> dict[str, PageSnapshot]:
    """BFS from '/' over internal links, up to `depth` hops and `max_pages` pages."""
    pages: dict[str, PageSnapshot] = {}
    seen: set[str] = {"/"}
    frontier: list[tuple[str, int]] = [("/", 0)]

    while frontier and len(pages) < max_pages:
        budget = max_pages - len(pages)
        batch, frontier = frontier[:budget], frontier[budget:]

        async def fetch_one(path: str, d: int) -> tuple[str, int, PageSnapshot]:
            async with semaphore:
                page = await capture_page(client, urljoin(base_url, path), known_hosts)
                return path, d, page

        results = await asyncio.gather(*(fetch_one(p, d) for p, d in batch))
        next_frontier: list[tuple[str, int]] = []
        for path, d, page in results:
            pages[path] = page
            if d < depth:
                for link in page.internal_links:
                    if link not in seen:
                        seen.add(link)
                        next_frontier.append((link, d + 1))
        frontier = frontier + next_frontier

    return pages


def _playwright_importable() -> bool:
    try:
        import playwright.async_api  # noqa: F401
    except ImportError:
        return False
    return True


async def _render_word_counts(pages: dict[str, PageSnapshot], base_url: str) -> None:
    """Fill in `word_count_rendered` for every page using a headless browser."""
    from playwright.async_api import async_playwright
    from selectolax.lexbor import LexborHTMLParser

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page_obj = await browser.new_page()
            for path, snapshot in pages.items():
                await page_obj.goto(urljoin(base_url, path))
                html = await page_obj.content()
                tree = LexborHTMLParser(html)
                body = tree.css_first("body")
                text = body.text(deep=True, separator=" ", strip=True) if body else ""
                snapshot.word_count_rendered = len([w for w in text.split() if w])
        finally:
            await browser.close()


async def capture_site(
    base_url: str,
    known_hosts: set[str] | None = None,
    paths_file: str | Path | None = None,
    render: bool = False,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> SiteSnapshot:
    """Snapshot an entire site: robots.txt, sitemap, and a crawl of its pages."""
    hosts = known_hosts or known_hosts_for(base_url)
    semaphore = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=10.0) as client:
        robots_txt = await fetch_robots_txt(client, base_url)
        sitemap_paths = await fetch_sitemap_paths(client, base_url, hosts)

        extra_paths: set[str] = set()
        if paths_file:
            extra_paths = {
                line.strip()
                for line in Path(paths_file).read_text(encoding="utf-8").splitlines()
                if line.strip()
            }

        pages = await _bfs_crawl(client, base_url, hosts, semaphore)

        missing = (sitemap_paths | extra_paths) - set(pages)
        if missing and len(pages) < MAX_CRAWL_PAGES:
            take = list(missing)[: MAX_CRAWL_PAGES - len(pages)]

            async def fetch_extra(path: str) -> tuple[str, PageSnapshot]:
                async with semaphore:
                    page = await capture_page(client, urljoin(base_url, path), hosts)
                    return path, page

            for path, page in await asyncio.gather(*(fetch_extra(p) for p in take)):
                pages[path] = page

        if render:
            if _playwright_importable():
                await _render_word_counts(pages, base_url)
            else:
                print(
                    "warning: --render requested but playwright is not installed; "
                    "skipping rendered-HTML checks",
                    file=sys.stderr,
                )

    return SiteSnapshot(
        base_url=base_url,
        robots_txt=robots_txt,
        sitemap_paths=sorted(sitemap_paths),
        pages=pages,
        captured_at=datetime.now(UTC),
    )
