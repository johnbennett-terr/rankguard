"""Orchestrates running all registered rules across matched before/after page pairs."""

from __future__ import annotations

import sys

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity, SiteSnapshot
from rankguard.rules.registry import PAGE_RULES, SITE_RULES

# Labels that soften a finding's severity instead of removing it outright.
_LABEL_DOWNGRADED_RULES = {"title_changed", "meta_description_changed", "heading_changed"}


def _find_rule(rule_id: str):
    for rule in PAGE_RULES:
        module = sys.modules[rule.__module__]
        if getattr(module, "RULE_ID", None) == rule_id:
            return rule
    return None


def diff_pages(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    """Run every registered page rule against one before/after page pair.

    `status_code_changed` runs first, regardless of registry order. If the
    page became an error page, every other page rule's comparison is noise
    — a 404/500 page's missing title, canonical, structured data, etc. all
    reflect a generic error page, not an independent regression — so the
    rest of the rules are skipped entirely for that pair. Resolved fresh
    each call (not cached) so tests that monkeypatch PAGE_RULES see it.
    """
    status_rule = _find_rule("status_code_changed")
    if status_rule is not None:
        status_findings = status_rule(before, after, ctx)
        if status_findings:
            return status_findings

    findings: list[Finding] = []
    for rule in PAGE_RULES:
        if rule is status_rule:
            continue
        findings.extend(rule(before, after, ctx))
    return findings


def _fold_cascading_link_findings(findings: list[Finding]) -> list[Finding]:
    """If a path has both a `status_code_changed` finding and an
    `internal_link_broken` finding (the page itself broke, and something
    still links to it), the status code regression is the root cause —
    fold the broken-link finding's `related_paths` into it instead of
    reporting both.
    """
    status_code_findings = {f.page_path: f for f in findings if f.rule_id == "status_code_changed"}
    kept: list[Finding] = []
    for finding in findings:
        target = status_code_findings.get(finding.page_path)
        if finding.rule_id == "internal_link_broken" and target is not None:
            target.related_paths = sorted(set(target.related_paths) | set(finding.related_paths))
            continue
        kept.append(finding)
    return kept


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

    findings = _fold_cascading_link_findings(findings)

    if "seo-change-intended" in ctx.labels:
        for finding in findings:
            if finding.rule_id in _LABEL_DOWNGRADED_RULES:
                finding.severity = Severity.INFO
                # The human declared the change intended: nothing left to judge.
                finding.judgeable = False

    return findings
