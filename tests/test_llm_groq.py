"""GroqClient (default provider) and provider selection. MockTransport only."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel

from rankguard.config import Config
from rankguard.llm.client import (
    GROQ_URL,
    CachingClient,
    GroqClient,
    LLMBadResponse,
    LLMHTTPError,
    LLMUnavailable,
    MistralClient,
    ToolSpec,
    make_client,
    provider_key_available,
)
from rankguard.llm.usage import UsageMeter

DUMMY = "gsk_dummy_groq_key_NEVER_LEAK_42"


class Answer(BaseModel):
    value: int


def _body(content=None, tool_calls=None, reasoning=None):
    msg = {"role": "assistant", "content": content}
    if tool_calls is not None:
        msg["tool_calls"] = tool_calls
    if reasoning is not None:
        msg["reasoning"] = reasoning
    return {
        "choices": [{"message": msg}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 300},
    }


def _groq(handler, sleeps=None, **kw):
    return GroqClient(
        model="openai/gpt-oss-20b",
        meter=kw.pop("meter", UsageMeter()),
        api_key=DUMMY,
        transport=httpx.MockTransport(handler),
        sleep=(sleeps.append if sleeps is not None else (lambda s: None)),
        **kw,
    )


def test_groq_request_shape_json_mode_and_reasoning():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json=_body('{"value": 3}', reasoning="thinking..."))

    out = _groq(handler, reasoning_effort="low", max_tokens=2048).complete_json("s", "u", Answer)
    assert out.value == 3
    assert seen["url"] == GROQ_URL
    assert seen["body"]["reasoning_effort"] == "low"
    assert seen["body"]["max_completion_tokens"] == 2048
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["auth"] == f"Bearer {DUMMY}"


def test_groq_tools_request_has_medium_effort_and_no_json_mode():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json=_body(
                tool_calls=[
                    {"id": "t", "function": {"name": "read_file", "arguments": '{"path":"a"}'}}
                ]
            ),
        )

    tool = ToolSpec(name="read_file", description="d", parameters={"type": "object"})
    turn = _groq(handler, reasoning_effort="medium").chat_with_tools(
        [{"role": "user", "content": "x"}], [tool]
    )
    assert turn.tool_calls[0].arguments == {"path": "a"}
    assert seen["body"]["reasoning_effort"] == "medium"
    assert "response_format" not in seen["body"]
    assert seen["body"]["tools"][0]["function"]["name"] == "read_file"


def test_groq_empty_content_is_retried_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(200, json=_body("", reasoning="long thoughts"))
        return httpx.Response(200, json=_body('{"value": 9}'))

    sleeps: list[float] = []
    meter = UsageMeter()
    assert _groq(handler, sleeps=sleeps, meter=meter).complete_json("s", "u", Answer).value == 9
    assert len(calls) == 3 and len(sleeps) == 2
    assert meter.calls == 3  # empty answers still cost tokens and are metered


def test_groq_empty_content_exhausts_retries():
    def handler(request):
        return httpx.Response(200, json=_body(None))

    with pytest.raises(LLMBadResponse, match="empty answer"):
        _groq(handler, retries=2).complete_json("s", "u", Answer)


def test_groq_empty_tool_turn_with_tool_calls_is_not_empty():
    def handler(request):
        return httpx.Response(
            200, json=_body("", tool_calls=[{"id": "1", "function": {"name": "x"}}])
        )

    turn = _groq(handler).chat_with_tools([], [])
    assert turn.tool_calls[0].name == "x"


def test_groq_429_honours_retry_after_capped_at_30s():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "7"})
        if len(calls) == 2:
            return httpx.Response(429, headers={"retry-after": "120"})
        return httpx.Response(200, json=_body('{"value": 1}'))

    sleeps: list[float] = []
    _groq(handler, sleeps=sleeps).complete_json("s", "u", Answer)
    assert sleeps == [7.0, 30.0]


def test_groq_429_gives_up_after_retries():
    def handler(request):
        return httpx.Response(429)

    with pytest.raises(LLMHTTPError) as exc:
        _groq(handler, retries=1).complete_json("s", "u", Answer)
    assert exc.value.status_code == 429
    assert "Groq returned 429" in str(exc.value)


def test_groq_key_never_in_errors_or_repr():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": f"Invalid API Key {DUMMY}"}})

    client = _groq(handler)
    with pytest.raises(LLMHTTPError) as exc:
        client.complete_json("s", "u", Answer)
    assert DUMMY not in str(exc.value)
    assert DUMMY not in repr(client)


def test_groq_needs_its_own_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "m")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(LLMUnavailable, match="GROQ_API_KEY"):
        GroqClient(model="openai/gpt-oss-20b")
    assert provider_key_available("mistral") and not provider_key_available("groq")


def test_make_client_providers(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", DUMMY)
    monkeypatch.setenv("MISTRAL_API_KEY", "m")
    meter = UsageMeter()
    g = make_client(
        "openai/gpt-oss-120b",
        meter,
        cache_dir=tmp_path,
        provider="groq",
        reasoning_effort="medium",
        max_tokens=8192,
    )
    assert isinstance(g, CachingClient) and isinstance(g.inner, GroqClient)
    assert g.inner.reasoning_effort == "medium" and g.inner.max_tokens == 8192
    m = make_client("mistral-small-latest", meter, cache_dir=None, provider="mistral")
    assert isinstance(m, MistralClient)
    with pytest.raises(LLMUnavailable):
        make_client("x", meter, provider="openai")


def test_default_config_is_groq_with_spec_models():
    llm = Config().llm
    assert llm.provider == "groq"
    assert llm.judge_model == "openai/gpt-oss-20b"
    assert llm.agent_model == "openai/gpt-oss-120b"
    assert llm.fallback_model == "qwen/qwen3.8-27b"
    assert (llm.judge_reasoning_effort, llm.agent_reasoning_effort) == ("low", "medium")


def test_fixture_start_server_refuses_busy_port():
    sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
    import fixture

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(16)
        port = busy.getsockname()[1]
        assert fixture.port_in_use(port)
        with pytest.raises(RuntimeError, match="already in use"):
            fixture.start_server("master", port)
