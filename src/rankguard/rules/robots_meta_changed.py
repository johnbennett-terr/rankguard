"""robots_meta_changed: noindex/nofollow newly added via <meta robots> or X-Robots-Tag."""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "robots_meta_changed"

_BLOCKING_TOKENS = {"noindex", "nofollow"}


def _blocking_tokens(value: str | None) -> set[str]:
    if not value:
        return set()
    tokens = {t.strip().lower() for t in value.split(",")}
    return tokens & _BLOCKING_TOKENS


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    before_tokens = _blocking_tokens(before.robots_meta) | _blocking_tokens(before.x_robots_tag)
    after_tokens = _blocking_tokens(after.robots_meta) | _blocking_tokens(after.x_robots_tag)

    if before_tokens or not after_tokens:
        return []  # only fire when newly blocking; already-blocking/still-clean are no-ops

    source = after.robots_meta if _blocking_tokens(after.robots_meta) else after.x_robots_tag
    message = "Page marked noindex" if "noindex" in after_tokens else "Page marked nofollow"

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=Severity.CRITICAL,
            before=before.robots_meta or before.x_robots_tag,
            after=source,
            message=message,
        )
    ]
