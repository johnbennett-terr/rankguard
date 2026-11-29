"""Smoke tests: the package should import cleanly and rule auto-discovery should run."""

import importlib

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


def test_rule_registry_discovers_page_rules():
    rule_ids = {
        importlib.import_module(fn.__module__).RULE_ID for fn in rankguard.rules.registry.PAGE_RULES
    }
    assert rule_ids == {
        "title_changed",
        "meta_description_changed",
        "heading_changed",
        "status_code_changed",
        "redirect_changed",
        "canonical_changed",
        "robots_meta_changed",
        "structured_data_changed",
        "hreflang_changed",
        "content_loss",
    }
    assert rankguard.rules.registry.ALL_RULES is rankguard.rules.registry.PAGE_RULES


def test_rule_registry_discovers_site_rules():
    rule_ids = {
        importlib.import_module(fn.__module__).RULE_ID for fn in rankguard.rules.registry.SITE_RULES
    }
    assert rule_ids == {
        "robots_txt_blocked",
        "internal_link_broken",
        "internal_links_lost",
        "hreflang_reciprocity",
    }


def test_models_importable():
    from rankguard.models import Finding, PageSnapshot, Severity, SiteSnapshot

    assert Severity.CRITICAL == "critical"
    assert Finding
    assert PageSnapshot
    assert SiteSnapshot
