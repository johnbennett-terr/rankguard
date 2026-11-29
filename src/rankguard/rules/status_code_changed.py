"""status_code_changed: 2xx -> 4xx/5xx is critical; 2xx -> 3xx is warning."""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "status_code_changed"


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_status, after_status = before.status_code, after.status_code
    if before_status == after_status:
        return []
    if not (200 <= before_status < 300):
        return []  # only regressions away from a healthy 2xx are in scope
    if 200 <= after_status < 300:
        return []  # still healthy

    if after_status >= 400:
        severity = Severity.CRITICAL
    elif 300 <= after_status < 400:
        severity = Severity.WARNING
    else:
        return []

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=severity,
            before=str(before_status),
            after=str(after_status),
            message=f"Page status code regressed from {before_status} to {after_status}",
        )
    ]
