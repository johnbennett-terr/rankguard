"""internal_links_lost: inlinks to a page drop >= 80% vs base. Site-level:
counts inlinks across the whole crawl on each side.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity, SiteSnapshot

RULE_ID = "internal_links_lost"
SCOPE = "site"

_DROP_THRESHOLD = 0.8


def _inlink_counts(site: SiteSnapshot) -> dict[str, int]:
    counts: dict[str, int] = {}
    page: PageSnapshot
    for page in site.pages.values():
        for link in page.internal_links:
            counts[link] = counts.get(link, 0) + 1
    return counts


def check(ctx: DiffContext) -> list[Finding]:
    before_counts = _inlink_counts(ctx.base)
    after_counts = _inlink_counts(ctx.head)

    findings: list[Finding] = []
    for path, before_count in before_counts.items():
        if before_count == 0:
            continue
        after_count = after_counts.get(path, 0)
        drop_ratio = (before_count - after_count) / before_count
        if drop_ratio >= _DROP_THRESHOLD:
            findings.append(
                Finding(
                    rule_id=RULE_ID,
                    page_path=path,
                    severity=Severity.WARNING,
                    before=f"{before_count} inlinks",
                    after=f"{after_count} inlinks",
                    message="Inlinks to this page dropped more than 80%",
                )
            )
    return findings
