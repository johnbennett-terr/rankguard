"""scripts/eval_llm.py scoring logic with FakeClient and hand-built
snapshots - no servers, no API."""

from __future__ import annotations

import sys
from pathlib import Path

from test_rules.conftest import make_page, make_site

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import eval_llm  # noqa: E402

from rankguard.llm.client import FakeClient, LLMHTTPError  # noqa: E402
from rankguard.llm.usage import UsageMeter  # noqa: E402

P = "/products/widget-b"


def _snapshots():
    master = make_site({P: make_page(P, title="Widget B | Acme"), "/": make_page("/", title="H")})
    judge = make_site({P: make_page(P, title="Shop Now | Acme"), "/": make_page("/", title="H")})
    orig = make_site({P: make_page(P, title="Widget B | Acme"), "/": make_page("/", title="")})
    return {"master": master, "judge-title-keyword-lost": judge, "title-removed": orig}


EXPECTATIONS = {
    "judge-title-keyword-lost": {
        "expected_findings": [
            {"rule_id": "title_changed", "page_path": P, "severity": "warning", "message": "m"}
        ],
        "expected_after_judge": [
            {"rule_id": "title_changed", "page_path": P, "severity": ["critical"]}
        ],
    },
    "title-removed": {
        "expected_findings": [
            {"rule_id": "title_changed", "page_path": "/", "severity": "critical", "message": "m"}
        ]
    },
}


def _v(sev):
    return {
        "verdicts": [
            {
                "id": 1,
                "verdict": "escalate",
                "new_severity": sev,
                "intent_preserved": False,
                "keywords_lost": [],
                "rationale": "r",
            }
        ]
    }


def test_judge_eval_accuracy_consistency_and_guardrail():
    meter = UsageMeter()
    fake = FakeClient(json_responses=[_v("critical"), _v("critical"), _v("warning")], meter=meter)
    result = eval_llm.run_judge_eval(
        _snapshots(), EXPECTATIONS, lambda m: fake, runs=3, meter=meter
    )
    assert result["status"] == "ok"
    case = result["cases"][0]
    assert case["runs"] == ["critical", "critical", "warning"]
    assert case["correct"] and case["majority_correct"]
    assert not case["consistent"]
    assert result["accuracy"] == 1.0
    assert result["consistency"] == 0.0
    # title removal is never judged -> no extra call, recall intact
    assert result["guardrail_recall"] == {"hit": 1, "expected": 1, "missed": []}
    assert result["usage"]["calls"] == 3


def test_judge_eval_blocked_when_api_unusable():
    fake = FakeClient(json_responses=[LLMHTTPError(402, "Mistral returned 402: billing")])
    result = eval_llm.run_judge_eval(_snapshots(), EXPECTATIONS, lambda m: fake, runs=3)
    assert result["status"] == "blocked"
    assert "402" in result["reason"]


def test_render_sections_ok_and_blocked(tmp_path, monkeypatch):
    fake = FakeClient(json_responses=[_v("critical")])
    ok = eval_llm.run_judge_eval(_snapshots(), EXPECTATIONS, lambda m: fake, runs=1)
    ok["model"] = "m"
    text = eval_llm.render_llm_sections({"judge": ok})
    assert "Verdict accuracy: 1/1" in text
    blocked = eval_llm.render_llm_sections({"judge": {"status": "blocked", "reason": "402"}})
    assert "**Blocked:** 402" in blocked

    results = tmp_path / "eval-llm.json"
    md = tmp_path / "eval-results.md"
    md.write_text("# RankGuard eval results\n\nold\n", encoding="utf-8")
    monkeypatch.setattr(eval_llm, "RESULTS_LLM", results)
    eval_llm.save_result("judge", {"status": "blocked", "reason": "x"}, results)
    monkeypatch.setattr(
        eval_llm,
        "load_results",
        lambda path=results: eval_llm.json.loads(results.read_text(encoding="utf-8")),
    )
    eval_llm.render_into_results_md(md)
    eval_llm.render_into_results_md(md)  # idempotent: section replaced, not duplicated
    out = md.read_text(encoding="utf-8")
    assert out.count("## LLM layer") == 1
    assert out.startswith("# RankGuard eval results")


def test_spend_guard(monkeypatch, tmp_path):
    ledger = tmp_path / "spend.jsonl"
    monkeypatch.setattr(eval_llm, "LEDGER", ledger)
    assert eval_llm.spend_guard() is None
    ledger.write_text('{"cost_usd": 3.5}\n', encoding="utf-8")
    assert "cap" in eval_llm.spend_guard()
