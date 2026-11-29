"""heading_changed: a clean single-H1 page loses its H1 or gains extra ones."""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "heading_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_h1s = before.h1s
    after_h1s = after.h1s

    if len(before_h1s) != 1:
        return []  # nothing clean to regress from
    if len(after_h1s) == 1:
        return []  # still exactly one H1; text-only changes aren't flagged

    message = "H1 removed" if not after_h1s else "Page now has multiple H1s"
    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=Severity.WARNING,
            before=before_h1s[0],
            after=after_h1s[0] if after_h1s else None,
            message=message,
        )
    ]
