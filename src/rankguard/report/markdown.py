"""Renders a list of Findings as a PR comment (Markdown)."""

from __future__ import annotations

from rankguard.models import Finding, Severity

MAX_ROWS = 60
MARKER = "<!-- rankguard -->"

_SEVERITY_ORDER = [Severity.CRITICAL, Severity.WARNING, Severity.INFO]


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def judge_note(finding: Finding) -> str:
    """One-line judge annotation, or "" when the judge didn't touch it."""
    j = finding.judge
    if j is None:
        return ""
    if j.status == "judged":
        if j.verdict == "keep":
            head = f"judge: kept {finding.severity.value}"
        else:
            verb = "downgraded" if j.verdict == "downgrade" else "escalated"
            head = f"judge: {verb} {j.original_severity.value} -> {j.new_severity.value}"
        return f"{head}. {j.rationale or ''}".strip()
    if j.status == "budget":
        return "judge: skipped (LLM budget reached)"
    return "judge: unavailable"


def _usage_line(llm_usage: dict | None) -> str | None:
    if not llm_usage:
        return None
    return (
        f"<sub>LLM: {llm_usage.get('calls', 0)} call(s), "
        f"{llm_usage.get('cache_hits', 0)} cached, "
        f"~${llm_usage.get('cost_usd', 0.0):.4f}</sub>"
    )


def render(findings: list[Finding], marker: str = MARKER, llm_usage: dict | None = None) -> str:
    """Summary line + a table grouped by severity, capped at MAX_ROWS rows."""
    usage = _usage_line(llm_usage)
    if not findings:
        out = f"{marker}\n### RankGuard\n\nNo SEO regressions detected.\n"
        return out + (f"\n{usage}\n" if usage else "")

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
        note = judge_note(finding)
        if note:
            message += f" <br>*{_cell(note)}*"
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
    if usage:
        lines += ["", usage]
    return "\n".join(lines) + "\n"
