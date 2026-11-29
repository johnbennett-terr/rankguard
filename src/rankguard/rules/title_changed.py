"""title_changed: title removed/emptied -> critical; text changed -> warning."""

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

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=severity,
            before=before.title,
            after=after.title,
            message=message,
        )
    ]
