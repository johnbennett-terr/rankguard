"""hreflang_changed: an alternate removed from this page's own hreflang map
(or its values changed). Full cross-page reciprocity checking (page A still
points at B but B no longer points back) would need site-level context and
isn't implemented — see docs/PROGRESS.md Questions.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "hreflang_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    if before.hreflang == after.hreflang:
        return []

    before_str = ", ".join(sorted(before.hreflang)) or None
    after_str = ", ".join(sorted(after.hreflang)) or None
    removed = set(before.hreflang) - set(after.hreflang)
    message = "hreflang alternate removed" if removed else "hreflang alternates changed"

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=Severity.WARNING,
            before=before_str,
            after=after_str,
            message=message,
        )
    ]
