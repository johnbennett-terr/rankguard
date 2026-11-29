"""robots_txt_blocked: a path that was indexable on base becomes disallowed
for "*" on head. Site-level: reads both robots.txt bodies from ctx.

Only handles a single flat User-agent block per directive (the last
User-agent line seen applies to subsequent Disallow lines) — enough for
this project's fixture robots.txt, not a full robots.txt spec parser.
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, Severity

RULE_ID = "robots_txt_blocked"
SCOPE = "site"


def _disallowed_prefixes(robots_txt: str | None, agent: str = "*") -> list[str]:
    prefixes: list[str] = []
    current: str | None = None
    if not robots_txt:
        return prefixes
    for line in robots_txt.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            current = value
        elif key == "disallow" and current in (agent, "*") and value:
            prefixes.append(value)
    return prefixes


def _is_blocked(path: str, prefixes: list[str]) -> bool:
    return any(path.startswith(prefix) for prefix in prefixes)


def _common_glob(paths: list[str]) -> str:
    if len(paths) == 1:
        return paths[0]
    split = [p.strip("/").split("/") for p in paths]
    common: list[str] = []
    for parts in zip(*split, strict=False):
        if len(set(parts)) == 1:
            common.append(parts[0])
        else:
            break
    if common:
        return "/" + "/".join(common) + "/*"
    return sorted(paths)[0]


def check(ctx: DiffContext) -> list[Finding]:
    before_prefixes = _disallowed_prefixes(ctx.base.robots_txt)
    after_prefixes = _disallowed_prefixes(ctx.head.robots_txt)

    newly_blocked = sorted(
        path
        for path in ctx.base.pages
        if not _is_blocked(path, before_prefixes) and _is_blocked(path, after_prefixes)
    )
    if not newly_blocked:
        return []

    return [
        Finding(
            rule_id=RULE_ID,
            page_path=_common_glob(newly_blocked),
            severity=Severity.CRITICAL,
            before="allowed",
            after="disallowed",
            message="robots.txt now blocks a previously indexable path",
        )
    ]
