"""T6.3: judge_findings with FakeClient - verdicts, every failure path,
batching, budget, and the end-to-end guardrail."""

from __future__ import annotations

import json

import pytest
from test_llm_judge import NEVER_JUDGED
from test_rules.conftest import make_page, make_site

from rankguard.diff import diff_site
from rankguard.llm.client import BudgetExceeded, FakeClient, LLMHTTPError, LLMTimeout
from rankguard.llm.judge import (
    JudgeResponse,
    build_user_prompt,
    judge_findings,
    system_prompt,
    text_delta,
)
from rankguard.llm.usage import UsageMeter
from rankguard.models import Finding, Severity

PATH = "/products/widget-b"


def _title_finding(path=PATH):
    return Finding(
        rule_id="title_changed",
        page_path=path,
        severity=Severity.WARNING,
        message="Title text changed",
        before="Widget B | Acme",
        after="Shop Now | Acme",
        judgeable=True,
    )


def _sites(path=PATH):
    base = make_site(
        {path: make_page(path, title="Widget B | Acme", main_text="Widget B The premium widget.")}
    )
    head = make_site(
        {path: make_page(path, title="Shop Now | Acme", main_text="Widget B The premium widget.")}
    )
    return base, head


def _verdict(id=1, verdict="escalate", sev="critical", rationale="Product name removed."):
    return {
        "id": id,
        "verdict": verdict,
        "new_severity": sev,
        "intent_preserved": False,
        "keywords_lost": ["Widget B"],
        "rationale": rationale,
    }


@pytest.mark.parametrize(
    ("verdict", "sev", "expected_verdict", "expected_sev"),
    [
        ("keep", "warning", "keep", Severity.WARNING),
        ("downgrade", "info", "downgrade", Severity.INFO),
        ("escalate", "critical", "escalate", Severity.CRITICAL),
        # mislabelled verdicts are normalized from new_severity
        ("keep", "critical", "escalate", Severity.CRITICAL),
        ("escalate", "info", "downgrade", Severity.INFO),
    ],
)
def test_verdicts_apply(verdict, sev, expected_verdict, expected_sev):
    f = _title_finding()
    base, head = _sites()
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1, verdict, sev)]}])
    judge_findings([f], base, head, fake)
    assert f.severity == expected_sev
    assert f.judge.status == "judged"
    assert f.judge.verdict == expected_verdict
    assert f.judge.original_severity == Severity.WARNING
    assert f.judge.new_severity == expected_sev
    assert f.judge.keywords_lost == ["Widget B"]
    assert f.judge.model == "fake-model"


def test_judge_cannot_dismiss_unknown_severity_is_bad_response():
    f = _title_finding()
    base, head = _sites()
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1, "dismiss", "none")]}])
    judge_findings([f], base, head, fake)
    assert f.severity == Severity.WARNING
    assert f.judge.status == "unavailable"


@pytest.mark.parametrize(
    "failure",
    [
        "this is not json",
        {"verdicts": "nope"},
        LLMTimeout("timed out"),
        LLMHTTPError(503, "Mistral returned 503"),
        RuntimeError("unexpected"),
    ],
    ids=["bad-json", "bad-shape", "timeout", "http-error", "unexpected"],
)
def test_failures_leave_finding_unchanged_and_tagged(failure):
    f = _title_finding()
    base, head = _sites()
    judge_findings([f], base, head, FakeClient(json_responses=[failure]))
    assert f.severity == Severity.WARNING
    assert f.judge.status == "unavailable"
    assert f.judge.verdict is None


def test_budget_stops_calls_and_tags_remaining():
    findings = [_title_finding(path=f"/p{i}") for i in range(4)]
    base = make_site({f"/p{i}": make_page(f"/p{i}") for i in range(4)})
    meter = UsageMeter(max_calls=2)
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1)]}] * 4, meter=meter)
    judge_findings(findings, base, base, fake)
    assert [f.judge.status for f in findings] == ["judged", "judged", "budget", "budget"]
    assert [f.severity for f in findings[2:]] == [Severity.WARNING, Severity.WARNING]
    assert len(fake.calls) == 3  # third refused by the budget, fourth never attempted
    assert meter.calls == 2


def test_budget_exceeded_raised_by_client_is_budget_status():
    f = _title_finding()
    base, head = _sites()
    judge_findings([f], base, head, FakeClient(json_responses=[BudgetExceeded("cap")]))
    assert f.judge.status == "budget"
    assert f.severity == Severity.WARNING


def test_missing_verdict_id_is_unavailable_for_that_finding_only():
    a = _title_finding()
    b = Finding(
        rule_id="meta_description_changed",
        page_path=PATH,
        severity=Severity.INFO,
        message="Meta description changed",
        before="x",
        after="y",
        judgeable=True,
    )
    base, head = _sites()
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1, "escalate", "critical")]}])
    judge_findings([a, b], base, head, fake)
    assert len(fake.calls) == 1  # same page -> one batched call
    assert a.judge.status == "judged"
    assert b.judge.status == "unavailable"
    assert b.severity == Severity.INFO


def test_batches_per_page_with_batch_size():
    findings = [_title_finding() for _ in range(6)]
    base, head = _sites()
    batch1 = {"verdicts": [_verdict(i, "keep", "warning") for i in range(1, 6)]}
    batch2 = {"verdicts": [_verdict(1, "keep", "warning")]}
    fake = FakeClient(json_responses=[batch1, batch2])
    judge_findings(findings, base, head, fake, batch_size=5)
    assert len(fake.calls) == 2
    assert all(f.judge.status == "judged" for f in findings)


def test_no_client_marks_unavailable_without_changes():
    f = _title_finding()
    base, head = _sites()
    judge_findings([f], base, head, None)
    assert f.judge.status == "unavailable"
    assert f.severity == Severity.WARNING


def test_guardrail_end_to_end_only_judgeable_findings_reach_the_llm():
    """Mixed findings, some with `judgeable` forced on never-judged rules:
    the prompt sent to the LLM contains only the legitimate candidate."""
    candidate = _title_finding()
    forced = [
        Finding(
            rule_id=r,
            page_path=PATH,
            severity=Severity.CRITICAL,
            message=f"MARKER-{r}",
            judgeable=True,
        )
        for r in sorted(NEVER_JUDGED)
    ]
    unmarked = Finding(
        rule_id="title_changed", page_path=PATH, severity=Severity.CRITICAL, message="MARKER-x"
    )
    base, head = _sites()
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1, "downgrade", "info")]}])
    judge_findings([*forced, unmarked, candidate], base, head, fake)

    assert len(fake.calls) == 1
    sent = fake.calls[0]["user"]
    assert "MARKER-" not in sent
    doc = sent.split("\n\nReturn ")[0]
    payload = json.loads(doc[doc.index("{") :])
    assert [f["rule_id"] for f in payload["findings"]] == ["title_changed"]
    for f in [*forced, unmarked]:
        assert f.judge is None
        assert f.severity == Severity.CRITICAL


def test_label_downgraded_findings_never_reach_the_llm():
    base = make_site({"/": make_page(title="Old | X")})
    head = make_site({"/": make_page(title="New | X")})
    findings = diff_site(base, head, {"seo-change-intended"})
    fake = FakeClient()
    judge_findings(findings, base, head, fake)
    assert fake.calls == []


def test_rationale_is_capped_and_whitespace_collapsed():
    f = _title_finding()
    base, head = _sites()
    fake = FakeClient(json_responses=[{"verdicts": [_verdict(1, rationale="word\n\n " * 500)]}])
    judge_findings([f], base, head, fake)
    assert len(f.judge.rationale) <= 400
    assert "\n" not in f.judge.rationale


def test_prompt_contains_rubric_and_injection_warning():
    sys_prompt = system_prompt()
    for rule in ("title_changed", "meta_description_changed", "content_loss"):
        assert rule in sys_prompt
    assert "never further" in sys_prompt  # cannot dismiss
    assert "untrusted" in sys_prompt


def test_content_loss_prompt_includes_removed_text():
    before = make_page(
        "/blog/x",
        main_text="Step one: clean it. Step two: oil it. Thanks for reading. Subscribe now.",
    )
    after = make_page("/blog/x", main_text="Thanks for reading. Subscribe now.")
    f = Finding(
        rule_id="content_loss",
        page_path="/blog/x",
        severity=Severity.WARNING,
        message="Raw word count dropped more than 30%",
        judgeable=True,
    )
    user = build_user_prompt("/blog/x", [(1, f)], before, after)
    assert "Step one: clean it." in user
    delta = text_delta(before.main_text, after.main_text)
    assert delta["removed_text"].startswith("Step one")
    assert delta["removed_words"] == 8
    assert delta["added_text"] == ""


def test_meta_prompt_lists_pages_with_identical_new_description():
    a = make_page("/products/widget-a", meta_description="Sturdy everyday widget.")
    d_before = make_page("/products/widget-d", meta_description="Industrial widget.")
    d_after = make_page("/products/widget-d", meta_description="Sturdy everyday widget.")
    head = make_site({"/products/widget-a": a, "/products/widget-d": d_after})
    f = Finding(
        rule_id="meta_description_changed",
        page_path="/products/widget-d",
        severity=Severity.INFO,
        message="Meta description changed",
        before="Industrial widget.",
        after="Sturdy everyday widget.",
        judgeable=True,
    )
    user = build_user_prompt("/products/widget-d", [(1, f)], d_before, d_after, head)
    doc = json.loads(user.split("\n\nReturn ")[0][user.index("{") :])
    assert doc["findings"][0]["other_pages_with_identical_new_description"] == [
        "/products/widget-a"
    ]


def test_judge_response_schema_round_trip():
    r = JudgeResponse.model_validate({"verdicts": [_verdict()]})
    assert r.verdicts[0].new_severity == "critical"
