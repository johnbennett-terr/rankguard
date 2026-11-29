"""Orchestrates running all registered rules across matched before/after page pairs."""

from __future__ import annotations

from rankguard.models import Finding, PageSnapshot
from rankguard.rules.registry import ALL_RULES


def diff_pages(before: PageSnapshot, after: PageSnapshot) -> list[Finding]:
    """Run every registered rule against one before/after page pair."""
    findings: list[Finding] = []
    for rule in ALL_RULES:
        findings.extend(rule(before, after))
    return findings


def diff_site(before_pages: list[PageSnapshot], after_pages: list[PageSnapshot]) -> list[Finding]:
    """Match pages by path across the two crawls and diff each pair.

    Stub for Phase 3 — pairing/matching logic (by path, with added/removed
    page handling) lands alongside the first cross-page rules.
    """
    raise NotImplementedError
