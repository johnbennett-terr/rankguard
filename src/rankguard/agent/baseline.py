"""Deterministic root-cause baseline (no LLM).

Ranks the PR's changed files for one finding by:
  +3  the file is one map_route() says renders the finding's page
      (page, layout chain, robots/sitemap/next.config, imported modules)
  +2  the file's diff hunks mention the finding's field (e.g. "canonical"
      for canonical_changed, "Disallow" for robots_txt_blocked)
  +1  the hunks mention a token of the page path (e.g. "widget-b")
Ties keep the diff's file order. The agent has to beat this to justify
its cost; both are scored side by side in scripts/eval_llm.py.
"""

from __future__ import annotations

import re

from rankguard.agent.tools import RepoSandbox, SandboxError
from rankguard.models import Finding, RootCause, SuspectedFile

FIELD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "title_changed": ("title", "seotitle", "metadata"),
    "meta_description_changed": ("description",),
    "canonical_changed": ("canonical", "alternates"),
    "robots_meta_changed": ("robots", "noindex", "nofollow", "index:"),
    "robots_txt_blocked": ("disallow", "robots", "rules"),
    "redirect_changed": ("redirect", "permanent", "destination"),
    "status_code_changed": ("notfound", "status", "404", "generatestaticparams", "dynamicparams"),
    "heading_changed": ("<h1", "h1"),
    "structured_data_changed": ("ld+json", "@type", "schema.org", "jsonld", "headline"),
    "hreflang_changed": ("hreflang", "languages", "alternates"),
    "hreflang_reciprocity": ("hreflang", "languages", "alternates"),
    "content_loss": ("body", "useeffect", "use client", "<p", "content"),
    "internal_link_broken": ("href", "<link", "<a "),
    "internal_links_lost": ("href", "<nav", "<link", "<a "),
}


def _changed_lines(diff_text: str) -> str:
    return "\n".join(
        line[1:]
        for line in diff_text.splitlines()
        if (line.startswith("+") or line.startswith("-")) and not line.startswith(("+++", "---"))
    ).lower()


def _route_files(sb: RepoSandbox, page_path: str) -> set[str]:
    if not page_path.startswith("/") or "*" in page_path:
        page_path = page_path.split("*")[0] or "/"
    try:
        r = sb.map_route(page_path)
    except SandboxError:
        return set()
    return {p for values in r.values() for p in values}


def _path_tokens(page_path: str) -> set[str]:
    return {t.lower() for t in re.split(r"[/*?#]+", page_path) if len(t) > 2}


def rank_files(finding: Finding, sb: RepoSandbox) -> list[tuple[str, int, list[str]]]:
    """[(path, score, reasons)] for every changed file, best first."""
    route = _route_files(sb, finding.page_path)
    for related in finding.related_paths[:5]:
        route |= _route_files(sb, related)
    keywords = FIELD_KEYWORDS.get(finding.rule_id, ())
    tokens = _path_tokens(finding.page_path)

    scored = []
    for order, fd in enumerate(sb.diff.values()):
        changed = _changed_lines(fd.text)
        score, reasons = 0, []
        if fd.path in route:
            score += 3
            reasons.append("renders the page (map_route)")
        hits = [k for k in keywords if k in changed]
        if hits:
            score += 2
            reasons.append(f"diff touches {', '.join(hits[:3])}")
        if any(t in changed for t in tokens):
            score += 1
            reasons.append("diff mentions the page path")
        scored.append((fd.path, score, reasons, order))
    scored.sort(key=lambda x: (-x[1], x[3]))
    return [(p, s, r) for p, s, r, _ in scored]


def _first_changed_line(diff_text: str) -> int | None:
    for line in diff_text.splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", line)
        if m:
            return int(m.group(1))
    return None


def explain_baseline(finding: Finding, sb: RepoSandbox) -> RootCause:
    ranked = rank_files(finding, sb)
    if not ranked:
        return RootCause(source="baseline", explanation="No changed files in the diff.")
    top = ranked[0]
    max_score = 6
    suspects = [
        SuspectedFile(
            path=path,
            line=_first_changed_line(sb.diff[path].text),
            confidence=round(score / max_score, 2),
        )
        for path, score, _ in ranked[:3]
    ]
    reasons = "; ".join(top[2]) or "only changed file"
    return RootCause(
        suspected_files=suspects,
        explanation=f"Most likely {top[0]} ({reasons}).",
        confidence="high" if top[1] >= 5 else "medium" if top[1] >= 3 else "low",
        source="baseline",
    )
