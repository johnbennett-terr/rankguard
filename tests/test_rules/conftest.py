"""Shared helpers for hand-built PageSnapshot/DiffContext rule tests."""

from datetime import UTC, datetime

from rankguard.models import DiffContext, HeadingNode, PageSnapshot, SiteSnapshot

BASE_URL = "https://fixture.rankguard.dev"


def make_page(path: str = "/", **overrides) -> PageSnapshot:
    defaults = {
        "url": f"{BASE_URL}{path}",
        "path": path,
        "status_code": 200,
    }
    defaults.update(overrides)
    return PageSnapshot(**defaults)


def make_heading(level: int, text: str) -> HeadingNode:
    return HeadingNode(level=level, text=text)


def make_site(
    pages: dict[str, PageSnapshot] | None = None, robots_txt: str | None = None
) -> SiteSnapshot:
    return SiteSnapshot(
        base_url=BASE_URL,
        robots_txt=robots_txt,
        pages=pages or {},
        captured_at=datetime.now(UTC),
    )


def make_ctx(
    labels: set[str] | None = None,
    base_pages: dict[str, PageSnapshot] | None = None,
    head_pages: dict[str, PageSnapshot] | None = None,
    base_robots_txt: str | None = None,
    head_robots_txt: str | None = None,
) -> DiffContext:
    base = make_site(base_pages, base_robots_txt)
    head = make_site(head_pages, head_robots_txt)
    return DiffContext(base=base, head=head, labels=labels or set())
