"""meta_description_changed: removed -> warning; text changed -> info.

A text change (both sides non-empty) is `judgeable`: the judge can tell a
harmless rephrase from, say, a description copy-pasted from another page.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "meta_description_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_desc = before.meta_description
    after_desc = after.meta_description
    if before_desc == after_desc:
        return []

    if before_desc and not after_desc:
        severity, message = Severity.WARNING, "Meta description removed"
    else:
        severity, message = Severity.INFO, "Meta description changed"

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=severity,
            before=before_desc,
            after=after_desc,
            message=message,
            judgeable=bool(before_desc and after_desc),
        )
    ]
