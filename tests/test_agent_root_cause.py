"""T7.3: the root-cause agent loop with FakeClient and scripted tool sequences."""

from __future__ import annotations

import json

import pytest
from test_agent_tools import DIFF, repo  # noqa: F401 - fixture re-export

from rankguard.agent.root_cause import FINAL_NUDGE, explain, parse_answer
from rankguard.agent.tools import RepoSandbox
from rankguard.llm.client import AssistantTurn, BudgetExceeded, FakeClient, LLMBadResponse
from rankguard.llm.usage import UsageMeter
from rankguard.models import Finding, Severity

CULPRIT = "site/app/products/[slug]/page.js"
FINDING = Finding(
    rule_id="canonical_changed",
    page_path="/products/widget-b",
    severity=Severity.CRITICAL,
    message="Canonical now points elsewhere",
    before="https://fixture.rankguard.dev/products/widget-b",
    after="https://fixture.rankguard.dev/products/widget-a",
)


def _call(name, args=None, id="c"):
    return AssistantTurn(tool_calls=[{"id": id, "name": name, "arguments": args or {}}])


def _final(path=CULPRIT, patch=None, confidence="high", line=13):
    return AssistantTurn(
        content=json.dumps(
            {
                "suspected_files": [{"path": path, "line": line, "confidence": 0.9}],
                "explanation": "The canonical is hard-coded to widget-a.",
                "patch": patch,
                "confidence": confidence,
            }
        )
    )


@pytest.fixture
def sb(repo):  # noqa: F811
    return RepoSandbox(repo, DIFF)


def test_scripted_happy_path(sb):
    fake = FakeClient(
        tool_responses=[
            _call("list_changed_files", id="1"),
            _call("get_file_diff", {"path": CULPRIT}, id="2"),
            _final(),
        ]
    )
    rc = explain(FINDING, sb, fake)
    assert rc.error is None
    assert rc.suspected_files[0].path == CULPRIT
    assert rc.suspected_files[0].line == 13
    assert rc.confidence == "high"
    assert rc.tool_calls == 2
    assert rc.source == "agent"
    # the second request carried the first tool's real output
    msgs = fake.calls[1]["messages"]
    tool_msg = msgs[-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "1"
    assert CULPRIT in tool_msg["content"]
    third = fake.calls[2]["messages"][-1]["content"]
    assert "+      canonical: `${SITE_URL}/products/widget-a`," in third
    # every request offered the tools; the finding brief went in as data
    assert all(c["tools"] for c in fake.calls)
    assert "canonical_changed" in fake.calls[0]["messages"][1]["content"]


def test_step_cap_forces_final_answer_with_low_confidence(sb):
    script = [_call("list_changed_files", id=str(i)) for i in range(8)] + [_final()]
    fake = FakeClient(tool_responses=script)
    rc = explain(FINDING, sb, fake, max_tool_calls=8)
    assert rc.tool_calls == 8
    assert rc.confidence == "low"  # capped, even though the model said high
    assert rc.suspected_files[0].path == CULPRIT
    last = fake.calls[-1]
    assert last["tools"] == []  # final request offers no tools
    assert last["messages"][-1]["content"] == FINAL_NUDGE
    assert len(fake.calls) == 9


def test_model_ignoring_the_nudge_is_an_error(sb):
    script = [_call("list_changed_files", id=str(i)) for i in range(3)]
    rc = explain(FINDING, sb, FakeClient(tool_responses=script), max_tool_calls=2)
    assert rc.error and "budget was exhausted" in rc.error
    assert rc.suspected_files == []


def test_parallel_calls_beyond_cap_get_error_results(sb):
    many = AssistantTurn(
        tool_calls=[{"id": str(i), "name": "list_changed_files", "arguments": {}} for i in range(5)]
    )
    fake = FakeClient(tool_responses=[many, _final()])
    rc = explain(FINDING, sb, fake, max_tool_calls=3)
    assert rc.tool_calls == 3
    tool_msgs = [m for m in fake.calls[1]["messages"] if m["role"] == "tool"]
    assert len(tool_msgs) == 5  # every call id still gets a result
    assert [m["content"].startswith("error: tool budget") for m in tool_msgs] == [
        False,
        False,
        False,
        True,
        True,
    ]
    assert fake.calls[1]["tools"] == []  # cap reached -> nudge
    assert rc.confidence == "low"


def test_token_cap(sb):
    fake = FakeClient(
        tool_responses=[_call("list_changed_files"), _call("list_changed_files"), _final()],
        prompt_tokens=25_000,
    )
    rc = explain(FINDING, sb, fake, max_tool_calls=8, max_tokens=40_000)
    assert rc.tool_calls == 2
    assert rc.confidence == "low"
    assert fake.calls[-1]["tools"] == []


def test_sandbox_violation_is_fed_back_not_raised(sb):
    fake = FakeClient(tool_responses=[_call("read_file", {"path": "../../etc/passwd"}), _final()])
    rc = explain(FINDING, sb, fake)
    assert rc.error is None
    assert fake.calls[1]["messages"][-1]["content"].startswith("error:")


def test_unparseable_tool_arguments_are_fed_back(sb):
    turn = AssistantTurn(
        tool_calls=[
            {"id": "x", "name": "read_file", "arguments_error": "arguments were not valid JSON"}
        ]
    )
    fake = FakeClient(tool_responses=[turn, _final()])
    rc = explain(FINDING, sb, fake)
    assert rc.tool_calls == 1
    assert "not valid JSON" in fake.calls[1]["messages"][-1]["content"]


def test_hallucinated_and_escaping_paths_are_dropped(sb):
    answer = AssistantTurn(
        content=json.dumps(
            {
                "suspected_files": [
                    {"path": "../../secret.js", "line": 1},
                    {"path": "C:/Windows/x.js"},
                    {"path": CULPRIT, "line": -4, "confidence": 7},
                ],
                "explanation": "x",
                "patch": None,
                "confidence": "certain",
            }
        )
    )
    rc = explain(FINDING, sb, FakeClient(tool_responses=[answer]))
    assert [f.path for f in rc.suspected_files] == [CULPRIT]
    assert rc.suspected_files[0].line is None
    assert rc.suspected_files[0].confidence == 1.0
    assert rc.confidence == "low"  # unknown label normalized


def test_bad_final_json_is_error_and_fenced_json_parses(sb):
    rc = explain(FINDING, sb, FakeClient(tool_responses=[AssistantTurn(content="I think page.js")]))
    assert rc.error and rc.error.startswith("bad_response")
    fenced = "Here you go:\n```json\n" + _final().content + "\n```"
    assert parse_answer(fenced).suspected_files[0].path == CULPRIT
    with pytest.raises(LLMBadResponse):
        parse_answer("")


def test_budget_exceeded_mid_loop(sb):
    meter = UsageMeter(max_calls=1)
    fake = FakeClient(tool_responses=[_call("list_changed_files"), _final()], meter=meter)
    rc = explain(FINDING, sb, fake)
    assert rc.error and rc.error.startswith("budget")
    assert rc.tool_calls == 1


def test_client_exception_scripted(sb):
    rc = explain(FINDING, sb, FakeClient(tool_responses=[BudgetExceeded("cap")]))
    assert rc.error.startswith("budget")


def test_patch_validation_hook(sb):
    patch = "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b"
    ok = explain(
        FINDING, sb, FakeClient(tool_responses=[_final(patch=patch)]), validate_patch=lambda p: True
    )
    assert ok.patch == patch + "\n" and ok.patch_valid is True
    bad = explain(
        FINDING,
        sb,
        FakeClient(tool_responses=[_final(patch=patch)]),
        validate_patch=lambda p: False,
    )
    assert bad.patch is None and bad.patch_valid is False
    assert bad.explanation  # explanation kept
    none = explain(
        FINDING, sb, FakeClient(tool_responses=[_final()]), validate_patch=lambda p: True
    )
    assert none.patch is None and none.patch_valid is None
