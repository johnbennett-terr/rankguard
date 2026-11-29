"""Semantic judgment over deterministic findings. Only invoked with --llm (Phase 6).

Stub: returns the finding unchanged. Real implementation (Mistral-backed)
is designed interactively with the human, per claude.md — not part of the
overnight run. No LLM API is called from this module yet.
"""

from __future__ import annotations

from rankguard.models import Finding, PageSnapshot


def judge(finding: Finding, before_page: PageSnapshot, after_page: PageSnapshot) -> Finding | None:
    """Stub for Phase 6: returns `finding` unchanged, never calls an LLM."""
    return finding
