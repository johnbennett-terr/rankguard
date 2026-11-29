"""internal_link_broken: a page links to a path that is 4xx/5xx on head and
wasn't already broken that way on base. Site-level: needs to look up each
link's target page in ctx.head.pages (and ctx.base.pages, to tell a new
break from a pre-existing one).
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, Severity

RULE_ID = "internal_link_broken"
SCOPE = "site"


def _is_error(status: int) -> bool:
    return 400 <= status < 600


def check(ctx: DiffContext) -> list[Finding]:
    findings: list[Finding] = []

    for path, after_page in ctx.head.pages.items():
        before_page = ctx.base.pages.get(path)
        before_links = set(before_page.internal_links) if before_page else set()

        for link in after_page.internal_links:
            target_after = ctx.head.pages.get(link)
            if target_after is None or not _is_error(target_after.status_code):
                continue

            target_before = ctx.base.pages.get(link)
            already_broken = target_before is not None and _is_error(target_before.status_code)
            if link in before_links and already_broken:
                continue  # pre-existing broken link, not a new regression

            before_status = target_before.status_code if target_before else "n/a"
            findings.append(
                Finding(
                    rule_id=RULE_ID,
                    page_path=path,
                    severity=Severity.CRITICAL,
                    before=f"{link} ({before_status})",
                    after=f"{link} ({target_after.status_code})",
                    message="Internal link target returns 404",
                )
            )

    return findings
