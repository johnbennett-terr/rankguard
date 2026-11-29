"""Guarded site crawl for the playground: every hop (the initial request
AND every redirect) goes through `guard.check_hop` before it fires, plus
response-size/page-count/timeout limits. This is a deliberately separate
implementation from snapshot/capture.py rather than threading a
"trust this input" flag through the CLI's trusted-use crawl path — the
CLI never needs SSRF protection (it's run by a developer against URLs
they already control), and mixing the two would make it easy to
accidentally ship a code path that skips the guard.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from urllib.parse import urljoin

import httpx

from rankguard.models import PageSnapshot, SiteSnapshot
from rankguard.server import guard
from rankguard.snapshot.capture import known_hosts_for
from rankguard.snapshot.parser import parse_page

MAX_CRAWL_DEPTH = 3


async def _guarded_fetch_with_redirects(
    client: httpx.AsyncClient, url: str, deadline: float, max_hops: int = 5
) -> tuple[httpx.Response, list[tuple[int, str]], str]:
    chain: list[tuple[int, str]] = []
    current = url
    response: httpx.Response | None = None
    for _ in range(max_hops + 1):
        if time.monotonic() > deadline:
            raise guard.GuardError("Job exceeded its time budget")
        guard.check_hop(current)
        response = await client.get(current, follow_redirects=False)
        if response.is_redirect:
            location = response.headers.get("location", "")
            next_url = str(httpx.URL(current).join(location))
            chain.append((response.status_code, next_url))
            current = next_url
            continue
        break
    assert response is not None
    return response, chain, current


async def guarded_capture_page(
    client: httpx.AsyncClient, url: str, known_hosts: set[str], deadline: float
) -> PageSnapshot:
    response, chain, final_url = await _guarded_fetch_with_redirects(client, url, deadline)

    content_length = response.headers.get("content-length")
    guard.check_response_size(
        int(content_length) if content_length is not None else None, len(response.content)
    )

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


async def guarded_capture_site(
    base_url: str,
    *,
    max_pages: int = guard.MAX_PAGES_PER_SIDE,
    total_timeout: float = guard.TOTAL_JOB_TIMEOUT_S,
    per_request_timeout: float = guard.PER_REQUEST_TIMEOUT_S,
) -> SiteSnapshot:
    """Crawl `base_url` (BFS from "/", depth 3) the same way capture_site
    does, but with every hop guarded and hard page/size/time limits.
    """
    guard.check_hop(base_url)  # validate the entry point before anything else
    hosts = known_hosts_for(base_url)
    deadline = time.monotonic() + total_timeout

    pages: dict[str, PageSnapshot] = {}
    seen: set[str] = {"/"}
    frontier: list[tuple[str, int]] = [("/", 0)]

    async with httpx.AsyncClient(timeout=per_request_timeout) as client:
        robots_txt: str | None = None
        try:
            robots_url = urljoin(base_url, "/robots.txt")
            guard.check_hop(robots_url)
            response = await client.get(robots_url)
            if response.status_code == 200:
                robots_txt = response.text
        except (guard.GuardError, httpx.HTTPError):
            robots_txt = None

        while frontier and len(pages) < max_pages:
            if time.monotonic() > deadline:
                break
            path, depth = frontier.pop(0)
            if path in pages:
                continue

            try:
                page = await guarded_capture_page(client, urljoin(base_url, path), hosts, deadline)
            except guard.GuardError:
                continue  # skip a disallowed/oversized hop; don't abort the whole job

            pages[path] = page
            guard.check_page_count(len(pages))

            if depth < MAX_CRAWL_DEPTH:
                for link in page.internal_links:
                    if link not in seen:
                        seen.add(link)
                        frontier.append((link, depth + 1))

    return SiteSnapshot(
        base_url=base_url, robots_txt=robots_txt, pages=pages, captured_at=datetime.now(UTC)
    )
