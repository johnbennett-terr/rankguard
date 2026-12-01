"""Phase 6 judge: guardrail (T6.2) - which findings can ever reach the LLM."""

from __future__ import annotations

from test_rules.conftest import make_ctx, make_page, make_site

from rankguard.diff import diff_site
from rankguard.llm.judge import JUDGEABLE_RULES, select_for_judge
from rankguard.models import Finding, Severity
from rankguard.rules.content_loss import check as content_loss
from rankguard.rules.meta_description_changed import check as meta_description_changed
from rankguard.rules.registry import PAGE_RULES, SITE_RULES
from rankguard.rules.title_changed import check as title_changed

NEVER_JUDGED = {
    "robots_meta_changed",
    "robots_txt_blocked",
    "status_code_changed",
    "redirect_changed",
    "canonical_changed",
    "hreflang_changed",
    "hreflang_reciprocity",
    "structured_data_changed",
    "internal_link_broken",
    "internal_links_lost",
}


def _rule_ids() -> set[str]:
    import sys

    return {sys.modules[r.__module__].RULE_ID for r in [*PAGE_RULES, *SITE_RULES]}


def test_allowlist_is_exactly_the_spec_set():
    assert JUDGEABLE_RULES == {
        "title_changed",
        "meta_description_changed",
        "heading_changed",
        "content_loss",
    }


def test_every_registered_rule_is_classified():
    ids = _rule_ids()
    assert ids <= JUDGEABLE_RULES | NEVER_JUDGED, ids - (JUDGEABLE_RULES | NEVER_JUDGED)
    assert not (JUDGEABLE_RULES & NEVER_JUDGED)


def test_non_judgeable_rules_never_selected_even_if_flag_forced():
    forced = [
        Finding(rule_id=r, page_path="/", severity=Severity.CRITICAL, message="x", judgeable=True)
        for r in sorted(NEVER_JUDGED)
    ]
    assert select_for_judge(forced) == []


def test_unmarked_findings_of_judgeable_rules_not_selected():
    f = Finding(rule_id="title_changed", page_path="/", severity="critical", message="removed")
    assert select_for_judge([f]) == []


def test_title_text_change_is_judgeable_but_removal_is_not():
    ctx = make_ctx()
    changed = title_changed(make_page(title="A | X"), make_page(title="B | X"), ctx)
    removed = title_changed(make_page(title="A | X"), make_page(title=""), ctx)
    assert changed[0].judgeable and changed[0].severity == Severity.WARNING
    assert not removed[0].judgeable and removed[0].severity == Severity.CRITICAL


def test_meta_change_judgeable_removal_and_addition_not():
    ctx = make_ctx()
    changed = meta_description_changed(
        make_page(meta_description="a"), make_page(meta_description="b"), ctx
    )
    removed = meta_description_changed(
        make_page(meta_description="a"), make_page(meta_description=None), ctx
    )
    added = meta_description_changed(
        make_page(meta_description=None), make_page(meta_description="b"), ctx
    )
    assert changed[0].judgeable
    assert not removed[0].judgeable
    assert not added[0].judgeable


def test_content_loss_bands():
    ctx = make_ctx()

    def run(after: int) -> Finding | None:
        out = content_loss(make_page(word_count_raw=100), make_page(word_count_raw=after), ctx)
        return out[0] if out else None

    assert run(75) is None  # 25% drop: silent
    band_30 = run(60)  # 40% drop: new ambiguous band
    assert band_30.severity == Severity.WARNING and band_30.judgeable
    assert "30%" in band_30.message
    band_50 = run(40)  # 60% drop
    assert band_50.severity == Severity.WARNING and band_50.judgeable
    band_70 = run(20)  # 80% drop: a fact, not judged
    assert band_70.severity == Severity.CRITICAL and not band_70.judgeable


def test_rendered_vs_raw_content_loss_not_judgeable():
    out = content_loss(
        make_page(word_count_raw=10),
        make_page(word_count_raw=10, word_count_rendered=400),
        make_ctx(),
    )
    assert out and not out[0].judgeable


def test_seo_change_intended_label_clears_judgeable():
    base = make_site({"/": make_page(title="Old | X")})
    head = make_site({"/": make_page(title="New | X")})
    plain = diff_site(base, head)
    labelled = diff_site(base, head, {"seo-change-intended"})
    assert select_for_judge(plain)
    assert labelled[0].severity == Severity.INFO
    assert select_for_judge(labelled) == []


def test_unset_llm_fields_are_not_serialized():
    f = Finding(rule_id="title_changed", page_path="/", severity="warning", message="x")
    assert set(f.model_dump()) == {
        "rule_id",
        "page_path",
        "severity",
        "message",
        "before",
        "after",
        "clicks",
        "related_paths",
    }
    f.judgeable = True
    assert f.model_dump()["judgeable"] is True
