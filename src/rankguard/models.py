"""Core pydantic models shared across snapshot, rules, and report."""

from __future__ import annotations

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
    schema_type: str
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
    headings: list[HeadingNode] = []
    structured_data: list[StructuredDataBlock] = []
    internal_links: list[LinkInfo] = []
    hreflang: dict[str, str] = {}


class Finding(BaseModel):
    """Output of a single rule for a single page."""

    rule_id: str
    page_path: str
    severity: Severity
    message: str
    before: str | None = None
    after: str | None = None
