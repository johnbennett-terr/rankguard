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


def make_ctx(labels: set[str] | None = None) -> DiffContext:
    base = SiteSnapshot(base_url=BASE_URL, captured_at=datetime.now(UTC))
    head = SiteSnapshot(base_url=BASE_URL, captured_at=datetime.now(UTC))
    return DiffContext(base=base, head=head, labels=labels or set())
