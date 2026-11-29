"""internal_link_broken: a path is 4xx/5xx on head and wasn't already broken
that way on base, and at least one page still links to it. Site-level:
needs to look up each link's target page in ctx.head.pages (and
ctx.base.pages, to tell a new break from a pre-existing one).

Emits ONE finding per broken *target*, not one per linking page — a single
dead link referenced from every page in a shared footer should be one
finding with many `related_paths`, not sixteen identical rows. If the
target also has its own `status_code_changed` finding, diff_site folds
this finding's `related_paths` into that one instead (see
diff.py::_fold_cascading_link_findings) — the status code regression on
the target page itself is the root cause, broken inlinks to it are a
symptom of the same thing.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, Severity

RULE_ID = "internal_link_broken"
SCOPE = "site"


def _is_error(status: int) -> bool:
    return 400 <= status < 600


def check(ctx: DiffContext) -> list[Finding]:
    linking_pages: dict[str, set[str]] = {}
    after_status: dict[str, int] = {}
    before_status: dict[str, int | str] = {}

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

            linking_pages.setdefault(link, set()).add(path)
            after_status[link] = target_after.status_code
            before_status[link] = target_before.status_code if target_before else "n/a"

    findings: list[Finding] = []
    for target in sorted(linking_pages):
        pages = sorted(linking_pages[target])
        count = len(pages)
        findings.append(
            Finding(
                rule_id=RULE_ID,
                page_path=target,
                severity=Severity.CRITICAL,
                before=str(before_status[target]),
                after=str(after_status[target]),
                message=(
                    f"Internal link target returns {after_status[target]} "
                    f"(linked from {count} page{'s' if count != 1 else ''})"
                ),
                related_paths=pages,
            )
        )
    return findings
