"""content_loss: raw word count drops >50% (critical if >70%); or, when
rendered data exists, the raw count is much lower than the rendered count
(a sign the content only appears after client-side JS runs).
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "content_loss"

_WARNING_THRESHOLD = 0.5
_CRITICAL_THRESHOLD = 0.7


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_count, after_count = before.word_count_raw, after.word_count_raw

    if before_count > 0:
        drop_ratio = (before_count - after_count) / before_count
        if drop_ratio > _WARNING_THRESHOLD:
            severity = Severity.CRITICAL if drop_ratio > _CRITICAL_THRESHOLD else Severity.WARNING
            pct = 70 if severity == Severity.CRITICAL else 50
            return [
                Finding(
                    rule_id=RULE_ID,
                    page_path=before.path,
                    severity=severity,
                    before=f"{before_count} words",
                    after=f"{after_count} words",
                    message=f"Raw word count dropped more than {pct}%",
                )
            ]

    rendered = after.word_count_rendered
    if rendered and rendered > 0:
        rendered_drop = (rendered - after_count) / rendered
        if rendered_drop > _WARNING_THRESHOLD:
            return [
                Finding(
                    rule_id=RULE_ID,
                    page_path=before.path,
                    severity=Severity.CRITICAL,
                    before=f"{rendered} words (rendered)",
                    after=f"{after_count} words (raw)",
                    message="Raw word count is much lower than rendered word count",
                )
            ]

    return []
