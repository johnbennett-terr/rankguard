"""Renders a list of Findings as a PR comment (Markdown)."""

from __future__ import annotations

from rankguard.models import Finding, Severity

MAX_ROWS = 60
MARKER = "<!-- rankguard -->"

_SEVERITY_ORDER = [Severity.CRITICAL, Severity.WARNING, Severity.INFO]


def render(findings: list[Finding], marker: str = MARKER) -> str:
    """Summary line + a table grouped by severity, capped at MAX_ROWS rows."""
    if not findings:
        return f"{marker}\n### RankGuard\n\nNo SEO regressions detected.\n"

    counts = dict.fromkeys(_SEVERITY_ORDER, 0)
    for finding in findings:
        counts[finding.severity] += 1
    summary = ", ".join(f"{counts[s]} {s.value}" for s in _SEVERITY_ORDER if counts[s])

    ordered = sorted(findings, key=lambda f: _SEVERITY_ORDER.index(f.severity))
    shown, rest = ordered[:MAX_ROWS], ordered[MAX_ROWS:]

    lines = [
        marker,
        "### RankGuard",
        "",
        f"**{len(findings)} finding(s):** {summary}",
        "",
        "<details open>",
        "<summary>Findings</summary>",
        "",
        "| Severity | Rule | Page | Before -> After | Message |",
        "|---|---|---|---|---|",
    ]
    for finding in shown:
        before = finding.before if finding.before is not None else "-"
        after = finding.after if finding.after is not None else "-"
        message = finding.message
        if finding.related_paths:
            paths = ", ".join(finding.related_paths)
            message += (
                f" <details><summary>{len(finding.related_paths)} related page(s)</summary>"
                f"{paths}</details>"
            )
        lines.append(
            f"| {finding.severity.value} | {finding.rule_id} | {finding.page_path} "
            f"| {before} -> {after} | {message} |"
        )
    lines += ["", "</details>"]
    if rest:
        lines.append("")
        lines.append(f"...{len(rest)} more in JSON.")
    return "\n".join(lines) + "\n"
