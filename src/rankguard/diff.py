"""Orchestrates running all registered rules across matched before/after page pairs."""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity, SiteSnapshot
from rankguard.rules.registry import PAGE_RULES, SITE_RULES

# Labels that soften a finding's severity instead of removing it outright.
_LABEL_DOWNGRADED_RULES = {"title_changed", "meta_description_changed", "heading_changed"}


def diff_pages(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    """Run every registered page rule against one before/after page pair."""
    findings: list[Finding] = []
    for rule in PAGE_RULES:
        findings.extend(rule(before, after, ctx))
    return findings


def diff_site(
    base: SiteSnapshot, head: SiteSnapshot, labels: set[str] | None = None
) -> list[Finding]:
    """Pair base/head pages by normalized path, diff each pair, then run
    site-level rules once over the whole crawl.

    A path present only in `base` is only diffed if `head` also has an
    entry for it (even a 404 one) — the snapshot step is responsible for
    fetching every base path on head so this is always the case in
    practice. A path missing from head entirely (never fetched) can't be
    compared and is skipped. A path present only in `head` is a new page,
    not a regression, and is also skipped.
    """
    ctx = DiffContext(base=base, head=head, labels=labels or set())
    findings: list[Finding] = []

    for path, before in base.pages.items():
        after = head.pages.get(path)
        if after is None:
            continue
        findings.extend(diff_pages(before, after, ctx))

    for rule in SITE_RULES:
        findings.extend(rule(ctx))

    if "seo-change-intended" in ctx.labels:
        for finding in findings:
            if finding.rule_id in _LABEL_DOWNGRADED_RULES:
                finding.severity = Severity.INFO

    return findings
