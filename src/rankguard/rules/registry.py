"""Collects all rule functions for diff.py to run against each page pair.

Populated as rules land in Phase 3 (one entry per rules/<rule_id>.py).
"""

from __future__ import annotations

from rankguard.rules.base import Rule

ALL_RULES: list[Rule] = []
