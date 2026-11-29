"""Semantic judgment over deterministic findings. Only invoked with --llm (Phase 6)."""

from __future__ import annotations

from rankguard.models import Finding


def judge(finding: Finding) -> Finding:
    """Stub for Phase 6 — not called unless the CLI is run with --llm."""
    raise NotImplementedError
