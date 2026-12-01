"""Renders a list of Findings as ONE self-contained HTML file: inline CSS +
vanilla JS, no CDN, no external fonts/images. Works offline and as a CI
artifact; `render_html` is pure (no I/O) so the playground can reuse it.
"""

from __future__ import annotations

import difflib
import html as html_lib
from pathlib import Path

import jinja2

from rankguard.models import Finding, Severity

TEMPLATES_DIR = Path(__file__).parent / "templates"

_SEVERITY_ORDER = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}


def _env() -> jinja2.Environment:
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES_DIR),
        autoescape=jinja2.select_autoescape(["html", "j2"]),
    )


def _word_diff_html(before: str | None, after: str | None) -> str:
    """Word-level diff of `before` -> `after`, rendered as `<del>`/`<ins>`
    spans. Text content is escaped before being wrapped in those tags, so
    the result is safe to inject into the template unescaped.
    """
    if before is None and after is None:
        return "-"

    before_words = (before or "").split()
    after_words = (after or "").split()
    matcher = difflib.SequenceMatcher(a=before_words, b=after_words)

    parts: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.append(html_lib.escape(" ".join(before_words[i1:i2])))
        elif tag == "delete":
            parts.append(f"<del>{html_lib.escape(' '.join(before_words[i1:i2]))}</del>")
        elif tag == "insert":
            parts.append(f"<ins>{html_lib.escape(' '.join(after_words[j1:j2]))}</ins>")
        elif tag == "replace":
            parts.append(f"<del>{html_lib.escape(' '.join(before_words[i1:i2]))}</del>")
            parts.append(f"<ins>{html_lib.escape(' '.join(after_words[j1:j2]))}</ins>")

    rendered = " ".join(p for p in parts if p)
    return rendered or "-"


def _judge_view(f: Finding) -> dict | None:
    j = f.judge
    if j is None:
        return None
    if j.status != "judged":
        label = "judge skipped: budget" if j.status == "budget" else "judge unavailable"
        return {"badge": label, "kind": "na", "rationale": None, "keywords_lost": []}
    if j.verdict == "keep":
        label, kind = f"judge: kept {f.severity.value}", "keep"
    else:
        verb = "downgraded" if j.verdict == "downgrade" else "escalated"
        label = f"judge: {verb} {j.original_severity.value} → {j.new_severity.value}"
        kind = j.verdict
    return {
        "badge": label,
        "kind": kind,
        "rationale": j.rationale,
        "keywords_lost": j.keywords_lost,
    }


def _verdict(counts: dict[str, int]) -> str:
    if counts.get("critical"):
        return "block"
    if counts.get("warning"):
        return "warn"
    return "pass"


def render_html(findings: list[Finding], meta: dict | None = None) -> str:
    """Pure: findings + metadata (base_url, head_url, generated_at) -> one
    self-contained HTML string. No I/O other than reading the bundled
    Jinja2 template.
    """
    meta = meta or {}

    rows = [
        {
            "rule_id": f.rule_id,
            "page_path": f.page_path,
            "severity": f.severity.value,
            "diff_html": _word_diff_html(f.before, f.after),
            "message": f.message,
            "clicks": f.clicks,
            "related_paths": f.related_paths,
            "judge": _judge_view(f),
        }
        for f in findings
    ]
    rows.sort(
        key=lambda r: (_SEVERITY_ORDER[Severity(r["severity"])], r["rule_id"], r["page_path"])
    )

    counts = {"critical": 0, "warning": 0, "info": 0}
    for row in rows:
        counts[row["severity"]] += 1

    rule_ids = sorted({row["rule_id"] for row in rows})
    has_clicks = any(row["clicks"] is not None for row in rows)

    template = _env().get_template("report.html.j2")
    return template.render(
        meta=meta,
        rows=rows,
        counts=counts,
        verdict=_verdict(counts),
        rule_ids=rule_ids,
        has_clicks=has_clicks,
        has_llm=any(r["judge"] or r.get("root_cause") for r in rows),
    )
