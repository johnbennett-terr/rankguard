"""redirect_changed: a redirect's permanence or target changes."""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity
from rankguard.rules.base import known_hosts
from rankguard.urls import to_path

RULE_ID = "redirect_changed"

_PERMANENT = {301, 308}
_TEMPORARY = {302, 307}


def _kind(status: int) -> str | None:
    if status in _PERMANENT:
        return "permanent"
    if status in _TEMPORARY:
        return "temporary"
    return None


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    if not before.redirect_chain or not after.redirect_chain:
        return []  # not a redirect on both sides; status_code_changed covers that

    hosts = known_hosts(ctx)
    before_status, before_target = before.redirect_chain[0]
    after_status, after_target = after.redirect_chain[0]
    before_kind, after_kind = _kind(before_status), _kind(after_status)
    before_path = to_path(before_target, hosts)
    after_path = to_path(after_target, hosts)

    if before_kind == after_kind and before_path == after_path:
        return []

    changes = []
    if before_kind != after_kind:
        changes.append(f"{before_kind} -> {after_kind}")
    if before_path != after_path:
        changes.append(f"target {before_path} -> {after_path}")

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=before.path,
            severity=Severity.WARNING,
            before=f"{before_status} ({before_kind}) -> {before_path}",
            after=f"{after_status} ({after_kind}) -> {after_path}",
            message="Redirect changed: " + "; ".join(changes),
        )
    ]
