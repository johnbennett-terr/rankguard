"""hreflang_reciprocity: page A points its hreflang alternate at page B, but
B no longer lists A back (and did on base). Site-level: needs both A's and
B's hreflang maps on both sides of the diff.

`hreflang_changed` (a page rule) only sees one page's own map, so it can
catch "/fr/about dropped its en entry" but not "and therefore /about's fr
alternate is no longer reciprocated" — that needs cross-page context.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity
from rankguard.rules.base import known_hosts
from rankguard.urls import to_path

RULE_ID = "hreflang_reciprocity"
SCOPE = "site"


def _self_lang(page: PageSnapshot, path: str, hosts: set[str]) -> str | None:
    """The hreflang key under which `page` lists itself, if any."""
    for lang, href in page.hreflang.items():
        if to_path(href, hosts) == path:
            return lang
    return None


def check(ctx: DiffContext) -> list[Finding]:
    hosts = known_hosts(ctx)
    findings: list[Finding] = []

    for path_a, page_a in ctx.head.pages.items():
        if ctx.base.pages.get(path_a) is None:
            continue

        lang_a = _self_lang(page_a, path_a, hosts)
        if lang_a is None:
            continue

        for href_b in page_a.hreflang.values():
            path_b = to_path(href_b, hosts)
            if path_b is None or path_b == path_a:
                continue

            page_b_after = ctx.head.pages.get(path_b)
            page_b_before = ctx.base.pages.get(path_b)
            if page_b_after is None or page_b_before is None:
                continue

            reciprocated_before = to_path(page_b_before.hreflang.get(lang_a, ""), hosts) == path_a
            reciprocated_after = to_path(page_b_after.hreflang.get(lang_a, ""), hosts) == path_a
            if reciprocated_before and not reciprocated_after:
                findings.append(
                    Finding(
                        rule_id=RULE_ID,
                        page_path=path_a,
                        severity=Severity.WARNING,
                        before=f"{path_b} listed {lang_a} -> {path_a}",
                        after=f"{path_b} no longer lists {lang_a}",
                        message=f"{path_b} no longer reciprocates this page's hreflang alternate",
                    )
                )

    return findings
