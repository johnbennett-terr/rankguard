"""Core pydantic models shared across snapshot, rules, and report."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, HttpUrl


class Severity(StrEnum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class HeadingNode(BaseModel):
    level: int
    text: str


class StructuredDataBlock(BaseModel):
    schema_type: str | None
    raw: dict


class LinkInfo(BaseModel):
    href: str
    rel: list[str] = []
    status_code: int | None = None


class PageSnapshot(BaseModel):
    """Everything about one crawled page that a rule might need to compare."""

    url: HttpUrl
    path: str
    status_code: int
    title: str | None = None
    meta_description: str | None = None
    canonical: str | None = None
    robots_meta: str | None = None
    x_robots_tag: str | None = None
    headings: list[HeadingNode] = []
    structured_data: list[StructuredDataBlock] = []
    structured_data_errors: list[str] = []
    internal_links: list[str] = []
    hreflang: dict[str, str] = {}
    redirect_chain: list[tuple[int, str]] = []
    final_url: str | None = None
    word_count_raw: int = 0
    word_count_rendered: int | None = None

    @property
    def h1s(self) -> list[str]:
        """Text of every level-1 heading on the page, derived from `headings`."""
        return [h.text for h in self.headings if h.level == 1]


class SiteSnapshot(BaseModel):
    """A full crawl of one site (base or head) at a point in time."""

    base_url: str
    robots_txt: str | None = None
    sitemap_paths: list[str] = []
    pages: dict[str, PageSnapshot] = {}
    captured_at: datetime


@dataclass
class DiffContext:
    """Shared context passed to every rule: both site snapshots + active labels.

    Lives in models.py (rather than diff.py) so rule modules can import it
    without creating a cycle through diff.py -> rules/registry.py -> each
    rule module.
    """

    base: SiteSnapshot
    head: SiteSnapshot
    labels: set[str] = field(default_factory=set)


class Finding(BaseModel):
    """Output of a single rule for a single page (or site-level check)."""

    rule_id: str
    page_path: str
    severity: Severity
    message: str
    before: str | None = None
    after: str | None = None
    clicks: int | None = None
    related_paths: list[str] = []
