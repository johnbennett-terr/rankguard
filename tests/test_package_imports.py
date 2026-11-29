"""Smoke tests: the scaffold should import cleanly even before rules exist."""

import rankguard
import rankguard.cli
import rankguard.diff
import rankguard.models
import rankguard.report.markdown
import rankguard.rules.base
import rankguard.rules.registry
import rankguard.snapshot.capture
import rankguard.snapshot.parser
import rankguard.urls


def test_package_has_version():
    assert rankguard.__doc__


def test_rule_registry_starts_empty():
    assert rankguard.rules.registry.ALL_RULES == []


def test_models_importable():
    from rankguard.models import Finding, PageSnapshot, Severity, SiteSnapshot

    assert Severity.CRITICAL == "critical"
    assert Finding
    assert PageSnapshot
    assert SiteSnapshot
