"""T6.1: LLM client foundation. No test here touches the network: the
MistralClient tests use an httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import BaseModel

from rankguard.llm.cache import DiskCache, cache_key
from rankguard.llm.client import (
    AssistantTurn,
    BudgetExceeded,
    CachingClient,
    FakeClient,
    LLMBadResponse,
    LLMHTTPError,
    LLMTimeout,
    LLMUnavailable,
    MistralClient,
    ToolSpec,
    load_api_key,
)
from rankguard.llm.usage import UsageMeter, estimate_cost, ledger_total

DUMMY_KEY = "test-key-SHOULD-NEVER-LEAK-12345"


class Answer(BaseModel):
    value: int
    note: str = ""


def _ok_body(content=None, tool_calls=None, pt=50, ct=10):
    msg = {"role": "assistant", "content": content}
    if tool_calls is not None:
        msg["tool_calls"] = tool_calls
    return {"choices": [{"message": msg}], "usage": {"prompt_tokens": pt, "completion_tokens": ct}}


def _client(handler, meter=None, retries=2, sleeps=None):
    return MistralClient(
        model="mistral-small-latest",
        meter=meter or UsageMeter(),
        api_key=DUMMY_KEY,
        transport=httpx.MockTransport(handler),
        retries=retries,
        sleep=(sleeps.append if sleeps is not None else (lambda s: None)),
    )


# ---------------------------------------------------------------- FakeClient


def test_fake_client_complete_json_replays_in_order():
    fake = FakeClient(json_responses=[{"value": 1}, '{"value": 2, "note": "x"}', Answer(value=3)])
    assert fake.complete_json("s", "u", Answer).value == 1
    assert fake.complete_json("s", "u", Answer).note == "x"
    assert fake.complete_json("s", "u", Answer).value == 3
    assert len(fake.calls) == 3
    assert fake.meter.calls == 3


def test_fake_client_raises_scripted_exception():
    fake = FakeClient(json_responses=[LLMTimeout("slow")])
    with pytest.raises(LLMTimeout):
        fake.complete_json("s", "u", Answer)


def test_fake_client_bad_json_is_bad_response():
    fake = FakeClient(json_responses=["not json at all", {"wrong": "shape"}])
    with pytest.raises(LLMBadResponse):
        fake.complete_json("s", "u", Answer)
    with pytest.raises(LLMBadResponse):
        fake.complete_json("s", "u", Answer)


def test_fake_client_exhausted_is_bad_response():
    with pytest.raises(LLMBadResponse):
        FakeClient().complete_json("s", "u", Answer)


def test_fake_client_tool_turns():
    fake = FakeClient(
        tool_responses=[
            {"content": None, "tool_calls": [{"id": "a", "name": "t", "arguments": {"x": 1}}]},
            AssistantTurn(content="done"),
        ]
    )
    t1 = fake.chat_with_tools([{"role": "user", "content": "hi"}], [])
    assert t1.tool_calls[0].arguments == {"x": 1}
    assert fake.chat_with_tools([], []).content == "done"


def test_fake_client_respects_budget_calls():
    meter = UsageMeter(max_calls=2)
    fake = FakeClient(json_responses=[{"value": 1}] * 3, meter=meter)
    fake.complete_json("s", "u", Answer)
    fake.complete_json("s", "u", Answer)
    with pytest.raises(BudgetExceeded):
        fake.complete_json("s", "u", Answer)


def test_fake_client_respects_budget_cost():
    meter = UsageMeter(max_cost_usd=0.0001)
    fake = FakeClient(json_responses=[{"value": 1}] * 3, meter=meter, prompt_tokens=200)
    fake.complete_json("s", "u", Answer)  # costs 0.00022 at the fake price
    with pytest.raises(BudgetExceeded):
        fake.complete_json("s", "u", Answer)


# ---------------------------------------------------------------- UsageMeter


def test_estimate_cost_known_and_unknown_models():
    assert estimate_cost("mistral-small-latest", 1_000_000, 0) == pytest.approx(0.10)
    # unknown models are priced conservatively (like mistral-large)
    assert estimate_cost("mystery", 1_000_000, 1_000_000) == pytest.approx(8.0)


def test_meter_summary_and_ledger(tmp_path):
    ledger = tmp_path / "spend.jsonl"
    meter = UsageMeter(ledger_path=ledger, ledger_tag="t")
    meter.record("mistral-small-latest", 1000, 100, 0.5)
    meter.record("codestral-latest", 1000, 100, 0.5)
    meter.record_cache_hit()
    s = meter.summary()
    assert s.calls == 2 and s.cache_hits == 1
    assert s.prompt_tokens == 2000 and s.completion_tokens == 200
    assert set(s.by_model) == {"mistral-small-latest", "codestral-latest"}
    assert "2 calls (1 cached)" in s.line()
    assert ledger_total(ledger) == pytest.approx(s.cost_usd, rel=1e-3)
    assert ledger_total(tmp_path / "missing.jsonl") == 0.0


# ---------------------------------------------------------------- cache


def test_cache_key_changes_with_prompt_version_and_model():
    assert cache_key("m", "v1", "x") != cache_key("m", "v2", "x")
    assert cache_key("m", "v1", "x") != cache_key("m2", "v1", "x")
    assert cache_key("m", "v1", "x") == cache_key("m", "v1", "x")


def test_caching_client_second_call_is_free(tmp_path):
    fake = FakeClient(json_responses=[{"value": 7}])
    cached = CachingClient(fake, DiskCache(tmp_path), prompt_version="v1")
    assert cached.complete_json("s", "u", Answer).value == 7
    assert cached.complete_json("s", "u", Answer).value == 7  # no scripted item left
    assert fake.meter.calls == 1
    assert fake.meter.summary().cache_hits == 1


def test_caching_client_prompt_version_bump_misses(tmp_path):
    fake = FakeClient(json_responses=[{"value": 1}, {"value": 2}])
    CachingClient(fake, DiskCache(tmp_path), "v1").complete_json("s", "u", Answer)
    assert CachingClient(fake, DiskCache(tmp_path), "v2").complete_json("s", "u", Answer).value == 2


def test_caching_client_tool_turns(tmp_path):
    fake = FakeClient(tool_responses=[AssistantTurn(content="hi")])
    cached = CachingClient(fake, DiskCache(tmp_path))
    msgs = [{"role": "user", "content": "q"}]
    assert cached.chat_with_tools(msgs, []).content == "hi"
    assert cached.chat_with_tools(msgs, []).content == "hi"
    assert fake.meter.calls == 1


# ---------------------------------------------------------------- MistralClient


def test_mistral_complete_json_sends_json_mode_and_records_usage():
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json=_ok_body(content='{"value": 42}', pt=120, ct=8))

    meter = UsageMeter()
    result = _client(handler, meter).complete_json("sys", "user", Answer)
    assert result.value == 42
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["model"] == "mistral-small-latest"
    assert seen["auth"] == f"Bearer {DUMMY_KEY}"
    assert meter.summary().prompt_tokens == 120


def test_mistral_retries_429_then_succeeds():
    calls = []
    sleeps: list[float] = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, json={"message": "rate"})
        return httpx.Response(200, json=_ok_body(content='{"value": 1}'))

    assert _client(handler, sleeps=sleeps).complete_json("s", "u", Answer).value == 1
    assert len(calls) == 3
    assert len(sleeps) == 2


def test_mistral_gives_up_after_retries_on_5xx():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(LLMHTTPError) as exc:
        _client(handler).complete_json("s", "u", Answer)
    assert exc.value.status_code == 503
    assert len(calls) == 3  # 1 + 2 retries


def test_mistral_4xx_not_retried_and_key_not_in_message():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, json={"message": f"bad key {DUMMY_KEY}"})

    with pytest.raises(LLMHTTPError) as exc:
        _client(handler).complete_json("s", "u", Answer)
    assert len(calls) == 1
    assert DUMMY_KEY not in str(exc.value)


def test_mistral_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMTimeout):
        _client(handler).complete_json("s", "u", Answer)


def test_mistral_bad_json_content():
    def handler(request):
        return httpx.Response(200, json=_ok_body(content="I think the value is 3"))

    with pytest.raises(LLMBadResponse):
        _client(handler).complete_json("s", "u", Answer)


def test_mistral_tool_calls_parsed():
    def handler(request):
        body = json.loads(request.content)
        assert body["tools"][0]["function"]["name"] == "read_file"
        return httpx.Response(
            200,
            json=_ok_body(
                tool_calls=[
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": '{"path": "a.js"}'},
                    },
                    {"id": "c2", "function": {"name": "read_file", "arguments": "{oops"}},
                ]
            ),
        )

    tool = ToolSpec(name="read_file", description="d", parameters={"type": "object"})
    turn = _client(handler).chat_with_tools([{"role": "user", "content": "x"}], [tool])
    assert turn.tool_calls[0].arguments == {"path": "a.js"}
    assert turn.tool_calls[1].arguments_error
    msg = turn.to_message()
    assert msg["tool_calls"][0]["function"]["name"] == "read_file"


def test_mistral_budget_checked_before_request():
    def handler(request):  # pragma: no cover - must not be reached
        raise AssertionError("request made despite exhausted budget")

    with pytest.raises(BudgetExceeded):
        _client(handler, UsageMeter(max_calls=0)).complete_json("s", "u", Answer)


def test_mistral_without_key_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    assert load_api_key() is None
    with pytest.raises(LLMUnavailable):
        MistralClient(model="mistral-small-latest")


def test_load_api_key_from_dotenv(monkeypatch, tmp_path):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    (tmp_path / ".env").write_text(f"MISTRAL_API_KEY={DUMMY_KEY}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_api_key() == DUMMY_KEY


def test_mistral_repr_hides_key():
    client = MistralClient(model="m", api_key=DUMMY_KEY)
    assert DUMMY_KEY not in repr(client)
