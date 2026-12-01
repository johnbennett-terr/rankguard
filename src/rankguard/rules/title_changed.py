"""title_changed: title removed/emptied -> critical; text changed -> warning.

A text change (both sides non-empty) is `judgeable`: whether a reworded
title still targets the same query is a semantic question for the judge.
A removal is a fact and is never judged.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "title_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_title = (before.title or "").strip()
    after_title = (after.title or "").strip()
    if before_title == after_title:
        return []

    if before_title and not after_title:
        severity, message = Severity.CRITICAL, "Title tag removed"
    else:
        severity, message = Severity.WARNING, "Title text changed"
    judgeable = bool(before_title and after_title)

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=severity,
            before=before.title,
            after=after.title,
            message=message,
            judgeable=judgeable,
        )
    ]
