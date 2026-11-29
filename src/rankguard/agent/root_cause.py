"""Root-cause investigation agent. Implemented in Phase 7.

Stub: `explain` returns an empty RootCause without reading the repo or
calling an LLM. Real implementation is designed interactively with the
human, per claude.md — not part of the overnight run.
"""

from __future__ import annotations

from pydantic import BaseModel

from rankguard.models import Finding


class RootCause(BaseModel):
    suspected_files: list[str] = []
    explanation: str = ""
    patch: str | None = None


def explain(finding: Finding, repo_path: str, diff_text: str) -> RootCause:
    """Stub for Phase 7: returns an empty RootCause, never calls an LLM."""
    return RootCause()
