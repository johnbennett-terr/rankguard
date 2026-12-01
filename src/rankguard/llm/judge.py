"""Phase 6 semantic judge.

Rules report facts. A few facts are ambiguous ("the title text changed")
and only meaning can decide their severity; rules mark those findings
`judgeable`. This module sends ONLY those to an LLM.

Guardrail (enforced in code, not in the prompt): a finding reaches the
LLM only if `finding.judgeable` is True AND its rule is in
JUDGEABLE_RULES. A rule that wrongly set `judgeable` on, say, a noindex
finding still could not get it judged.
"""

from __future__ import annotations

from rankguard.models import Finding

# Rules whose findings may be judged (when the rule marked the finding).
JUDGEABLE_RULES: frozenset[str] = frozenset(
    {"title_changed", "meta_description_changed", "heading_changed", "content_loss"}
)


def is_judgeable(finding: Finding) -> bool:
    return finding.judgeable and finding.rule_id in JUDGEABLE_RULES


def select_for_judge(findings: list[Finding]) -> list[Finding]:
    """The only findings the judge may ever see."""
    return [f for f in findings if is_judgeable(f)]
