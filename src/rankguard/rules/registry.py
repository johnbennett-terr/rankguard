"""Auto-discovers every rule module under rankguard.rules and sorts it into
PAGE_RULES or SITE_RULES by its RULE_ID/SCOPE attributes.

Adding a new rule is just dropping a new rules/<rule_id>.py file with a
module-level RULE_ID, optional SCOPE ("page", default, or "site"), and a
`check` function — no manual registration step.
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import TYPE_CHECKING

import rankguard.rules as rules_pkg

if TYPE_CHECKING:
    from rankguard.rules.base import PageRule, SiteRule

_EXCLUDED_MODULES = {"base", "registry"}


def _discover() -> tuple[list[PageRule], list[SiteRule]]:
    page_rules: list[PageRule] = []
    site_rules: list[SiteRule] = []
    for module_info in sorted(pkgutil.iter_modules(rules_pkg.__path__), key=lambda m: m.name):
        name = module_info.name
        if name in _EXCLUDED_MODULES or name.startswith("_"):
            continue
        module = importlib.import_module(f"rankguard.rules.{name}")
        rule_id = getattr(module, "RULE_ID", None)
        check = getattr(module, "check", None)
        if rule_id is None or check is None:
            continue
        scope = getattr(module, "SCOPE", "page")
        if scope == "site":
            site_rules.append(check)
        else:
            page_rules.append(check)
    return page_rules, site_rules


PAGE_RULES, SITE_RULES = _discover()

# Kept for backwards compatibility with the Phase 1-2 scaffold / smoke test.
ALL_RULES = PAGE_RULES
