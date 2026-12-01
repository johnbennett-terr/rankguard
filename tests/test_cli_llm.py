"""T6.3: `--llm` through the CLI, report rendering of verdicts, and the
secret-leak guarantee for CLI output + every report format."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
from typer.testing import CliRunner

import rankguard.cli as cli
from rankguard.llm.client import FakeClient, LLMUnavailable, MistralClient
from rankguard.models import Finding, JudgeResult, PageSnapshot, Severity, SiteSnapshot
from rankguard.report.html import render_html
from rankguard.report.markdown import render as render_markdown

runner = CliRunner()
URL = "https://fixture.rankguard.dev"
DUMMY_KEY = "dummy-mistral-key-NEVER-LEAK-9876"


def _write_site(path, title):
    page = PageSnapshot(
        url=f"{URL}/products/widget-b",
        path="/products/widget-b",
        status_code=200,
        title=title,
        main_text="Widget B. The premium widget.",
    )
    site = SiteSnapshot(
        base_url=URL, pages={"/products/widget-b": page}, captured_at=datetime.now(UTC)
    )
    path.write_text(site.model_dump_json(), encoding="utf-8")


def _snapshots(tmp_path):
    base, head = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(base, "Widget B | Acme Widgets")
    _write_site(head, "Shop Now | Acme Widgets")
    return base, head


def _escalate():
    return {
        "verdicts": [
            {
                "id": 1,
                "verdict": "escalate",
                "new_severity": "critical",
                "intent_preserved": False,
                "keywords_lost": ["Widget B"],
                "rationale": "The product name is gone from the title.",
            }
        ]
    }


def test_without_llm_flag_title_change_is_warning_and_exit_0(tmp_path):
    base, head = _snapshots(tmp_path)
    out = tmp_path / "out.json"
    result = runner.invoke(cli.app, ["diff-snapshots", str(base), str(head), "--json", str(out)])
    assert result.exit_code == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert isinstance(data, list)  # unchanged shape without --llm
    assert data[0]["severity"] == "warning"
    assert "judge" not in data[0]


def test_llm_flag_escalation_changes_exit_code_and_reports(tmp_path, monkeypatch):
    base, head = _snapshots(tmp_path)
    fake_holder = {}

    def fake_builder(model, meter, cache_dir, prompt_version):
        fake_holder["model"] = model
        fake_holder["client"] = FakeClient(json_responses=[_escalate()], meter=meter, model=model)
        return fake_holder["client"]

    monkeypatch.setattr(cli, "_build_llm_client", fake_builder)
    j, md, html = tmp_path / "o.json", tmp_path / "o.md", tmp_path / "o.html"
    result = runner.invoke(
        cli.app,
        [
            "diff-snapshots",
            str(base),
            str(head),
            "--llm",
            "--json",
            str(j),
            "--md",
            str(md),
            "--html",
            str(html),
        ],
    )
    assert result.exit_code == 1, result.output
    assert "LLM usage: 1 calls" in result.output
    assert fake_holder["model"] == "mistral-small-latest"

    data = json.loads(j.read_text(encoding="utf-8"))
    assert data["llm_usage"]["calls"] == 1
    finding = data["findings"][0]
    assert finding["severity"] == "critical"
    assert finding["judge"]["verdict"] == "escalate"
    assert finding["judge"]["original_severity"] == "warning"

    md_text = md.read_text(encoding="utf-8")
    assert "judge: escalated warning -> critical" in md_text
    assert "LLM: 1 call(s)" in md_text
    html_text = html.read_text(encoding="utf-8")
    assert "judge: escalated warning" in html_text
    assert "The product name is gone" in html_text


def test_llm_model_override(tmp_path, monkeypatch):
    base, head = _snapshots(tmp_path)
    seen = {}

    def fake_builder(model, meter, cache_dir, prompt_version):
        seen["model"] = model
        return FakeClient(json_responses=[_escalate()], meter=meter, model=model)

    monkeypatch.setattr(cli, "_build_llm_client", fake_builder)
    runner.invoke(
        cli.app,
        ["diff-snapshots", str(base), str(head), "--llm", "--llm-model", "mistral-large-latest"],
    )
    assert seen["model"] == "mistral-large-latest"


def test_llm_without_key_degrades_to_rules_output(tmp_path, monkeypatch):
    base, head = _snapshots(tmp_path)

    def no_key(*_a, **_k):
        raise LLMUnavailable("MISTRAL_API_KEY is not set")

    monkeypatch.setattr(cli, "_build_llm_client", no_key)
    out = tmp_path / "o.json"
    result = runner.invoke(
        cli.app, ["diff-snapshots", str(base), str(head), "--llm", "--json", str(out)]
    )
    assert result.exit_code == 0
    assert "judge disabled" in result.output
    finding = json.loads(out.read_text(encoding="utf-8"))["findings"][0]
    assert finding["severity"] == "warning"
    assert finding["judge"]["status"] == "unavailable"


def test_max_llm_cost_zero_skips_on_budget(tmp_path, monkeypatch):
    base, head = _snapshots(tmp_path)
    monkeypatch.setattr(
        cli,
        "_build_llm_client",
        lambda model, meter, cache_dir, prompt_version: FakeClient(
            json_responses=[_escalate()], meter=meter
        ),
    )
    out = tmp_path / "o.json"
    runner.invoke(
        cli.app,
        [
            "diff-snapshots",
            str(base),
            str(head),
            "--llm",
            "--max-llm-cost",
            "0",
            "--json",
            str(out),
        ],
    )
    finding = json.loads(out.read_text(encoding="utf-8"))["findings"][0]
    assert finding["judge"]["status"] == "budget"
    assert finding["severity"] == "warning"


def test_secret_never_reaches_cli_output_or_reports(tmp_path, monkeypatch):
    """Real MistralClient (dummy key) against a mock API that echoes the key
    back in an error body: the key must appear nowhere we write."""
    base, head = _snapshots(tmp_path)
    monkeypatch.setenv("MISTRAL_API_KEY", DUMMY_KEY)

    def handler(request: httpx.Request):
        return httpx.Response(401, json={"message": f"invalid key {DUMMY_KEY}"})

    def builder(model, meter, cache_dir, prompt_version):
        return MistralClient(model=model, meter=meter, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(cli, "_build_llm_client", builder)
    j, md, html = tmp_path / "o.json", tmp_path / "o.md", tmp_path / "o.html"
    result = runner.invoke(
        cli.app,
        [
            "diff-snapshots",
            str(base),
            str(head),
            "--llm",
            "--json",
            str(j),
            "--md",
            str(md),
            "--html",
            str(html),
        ],
    )
    assert DUMMY_KEY not in result.output
    for p in (j, md, html):
        assert DUMMY_KEY not in p.read_text(encoding="utf-8")
    finding = json.loads(j.read_text(encoding="utf-8"))["findings"][0]
    assert finding["judge"]["status"] == "unavailable"


def _judged(verdict, original, new, rationale="<script>alert(1)</script> reason"):
    f = Finding(
        rule_id="title_changed",
        page_path="/p",
        severity=new,
        message="Title text changed",
        judgeable=True,
    )
    f.judge = JudgeResult(
        status="judged",
        verdict=verdict,
        original_severity=original,
        new_severity=new,
        rationale=rationale,
        keywords_lost=["widget"],
    )
    return f


def test_markdown_renders_each_judge_state():
    findings = [
        _judged("downgrade", Severity.WARNING, Severity.INFO, "Same intent."),
        _judged("keep", Severity.WARNING, Severity.WARNING, "Secondary keyword lost."),
        Finding(
            rule_id="content_loss",
            page_path="/b",
            severity=Severity.WARNING,
            message="m",
            judge=JudgeResult(status="budget"),
        ),
        Finding(
            rule_id="content_loss",
            page_path="/c",
            severity=Severity.WARNING,
            message="m",
            judge=JudgeResult(status="unavailable"),
        ),
    ]
    md = render_markdown(findings)
    assert "judge: downgraded warning -> info. Same intent." in md
    assert "judge: kept warning. Secondary keyword lost." in md
    assert "judge: skipped (LLM budget reached)" in md
    assert "judge: unavailable" in md


def test_html_judge_rationale_is_escaped():
    html = render_html([_judged("escalate", Severity.WARNING, Severity.CRITICAL)], {})
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "judge-escalate" in html
    assert "lost: widget" in html
