"""Shared rule contract.

Every rule module under rules/ exports:
    RULE_ID: str                              snake_case id, e.g. "title_changed"
    SCOPE: Literal["page", "site"] = "page"    "page" rules run once per before/after
                                                page pair; "site" rules run once per
                                                diff, reading cross-page data from ctx.
    check(...) -> list[Finding]                see PageRule / SiteRule below.

registry.py discovers modules under rules/ automatically by RULE_ID/SCOPE/check —
nothing needs to be imported here or registered by hand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol
from urllib.parse import urlsplit

from rankguard.models import Finding, PageSnapshot
from rankguard.snapshot.capture import PRODUCTION_DOMAIN

if TYPE_CHECKING:
    from rankguard.models import DiffContext


class PageRule(Protocol):
    def __call__(
        self, before: PageSnapshot, after: PageSnapshot, ctx: DiffContext
    ) -> list[Finding]: ...


class SiteRule(Protocol):
    def __call__(self, ctx: DiffContext) -> list[Finding]: ...


def known_hosts(ctx: DiffContext) -> set[str]:
    """Base host, head host, and the production domain — every host a
    canonical/hreflang/redirect target should normalize against."""
    hosts = {PRODUCTION_DOMAIN}
    for site in (ctx.base, ctx.head):
        host = urlsplit(site.base_url).netloc
        if host:
            hosts.add(host)
    return hosts
