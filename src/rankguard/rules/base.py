"""Shared rule contract. Every rule module exports one function matching this."""

from __future__ import annotations

from typing import Protocol

from rankguard.models import Finding, PageSnapshot


class Rule(Protocol):
    """A rule is a pure function: (before, after) -> list[Finding].

    No I/O, no LLM calls — those happen in snapshot/ and llm/ respectively.
    One rule per file in rules/, named `<rule_id>.py`.
    """

    def __call__(self, before: PageSnapshot, after: PageSnapshot) -> list[Finding]: ...
