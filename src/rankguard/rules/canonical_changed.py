"""canonical_changed: normalized canonical differs (a missing canonical counts
as differing too). Critical if it now points elsewhere, warning if removed.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity
from rankguard.rules.base import known_hosts
from rankguard.urls import to_path

RULE_ID = "canonical_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    hosts = known_hosts(ctx)
    before_path = to_path(before.canonical, hosts) if before.canonical else None
    after_path = to_path(after.canonical, hosts) if after.canonical else None

    if before_path == after_path:
        return []

    if before_path and not after_path:
        severity, message = Severity.WARNING, "Canonical tag removed"
    else:
        severity, message = Severity.CRITICAL, "Canonical points to a different page"

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=severity,
            before=before.canonical,
            after=after.canonical,
            message=message,
        )
    ]
