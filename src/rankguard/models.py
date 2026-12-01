"""Core pydantic models shared across snapshot, rules, and report."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, HttpUrl, model_serializer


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
    # Visible text of <main> (or <body>), capped. Context for the Phase 6 judge.
    main_text: str | None = None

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


class JudgeResult(BaseModel):
    """What the Phase 6 semantic judge did to a finding.

    status: "judged" (verdict applied), "unavailable" (parse failure,
    timeout, API error, no key) or "budget" (per-run budget hit). In the
    last two cases the finding's severity is untouched.
    """

    status: str
    verdict: str | None = None  # keep | downgrade | escalate
    original_severity: Severity | None = None
    new_severity: Severity | None = None
    intent_preserved: bool | None = None
    keywords_lost: list[str] = []
    rationale: str | None = None
    model: str | None = None


class SuspectedFile(BaseModel):
    path: str
    line: int | None = None
    confidence: float = 0.5


class RootCause(BaseModel):
    """Phase 7 root-cause agent output for one finding."""

    suspected_files: list[SuspectedFile] = []
    explanation: str = ""
    patch: str | None = None
    patch_valid: bool | None = None  # result of `git apply --check`; None = not checked
    confidence: str = "low"  # high | medium | low
    tool_calls: int = 0
    source: str = "agent"  # agent | baseline
    error: str | None = None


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
    # Phase 6: set by a rule when the fact alone can't decide severity and an
    # LLM may judge it. The judge additionally enforces a rule allowlist.
    judgeable: bool = False
    judge: JudgeResult | None = None
    # Phase 7
    root_cause: RootCause | None = None

    @model_serializer(mode="wrap")
    def _omit_unset_llm_fields(self, handler):
        """Keep deterministic output byte-identical to pre-Phase-6 reports:
        the LLM fields only appear once something set them."""
        data = handler(self)
        if isinstance(data, dict):
            if not data.get("judgeable"):
                data.pop("judgeable", None)
            for key in ("judge", "root_cause"):
                if data.get(key) is None:
                    data.pop(key, None)
        return data
