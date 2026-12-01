"""LLM client layer (Phase 6/7 shared foundation).

- `LLMClient` protocol: `complete_json` (structured output) and
  `chat_with_tools` (function calling). Everything above this layer (judge,
  root-cause agent) talks only to the protocol.
- `MistralClient`: plain httpx against the Mistral chat-completions API
  (no SDK dependency). Temperature 0, JSON mode, 30 s timeout, 2 retries
  with backoff on 429/5xx. The API key is read from the environment / .env
  and is never logged, repr'd, or put into an exception message.
- `FakeClient`: replays scripted responses. Every unit test uses it.
- `CachingClient`: wraps any client with the disk cache, so re-running the
  same PR costs nothing.

Usage and budget live in `rankguard.llm.usage`; the cache in
`rankguard.llm.cache`.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from rankguard.llm.cache import DiskCache, cache_key
from rankguard.llm.usage import UsageMeter

MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
DEFAULT_TIMEOUT = 30.0
DEFAULT_RETRIES = 2

T = TypeVar("T", bound=BaseModel)


# --------------------------------------------------------------------------- errors


class LLMError(Exception):
    """Base class for every LLM failure. Callers catch this and degrade."""

    reason = "error"


class LLMUnavailable(LLMError):
    """No API key / client not configured."""

    reason = "unavailable"


class LLMTimeout(LLMError):
    reason = "timeout"


class LLMBadResponse(LLMError):
    """The model answered, but not with something we can parse."""

    reason = "bad_response"


class LLMHTTPError(LLMError):
    reason = "http_error"

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class BudgetExceeded(LLMError):
    reason = "budget"


# --------------------------------------------------------------------------- data


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]

    def to_api(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = {}
    arguments_error: str | None = None  # set when the model sent unparseable JSON


class AssistantTurn(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] = []

    def to_message(self) -> dict:
        """The assistant message to append to the conversation history."""
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                }
                for tc in self.tool_calls
            ]
        return msg


class LLMClient(Protocol):
    model: str
    meter: UsageMeter

    def complete_json(self, system: str, user: str, schema: type[T]) -> T: ...

    def chat_with_tools(self, messages: list[dict], tools: list[ToolSpec]) -> AssistantTurn: ...


def json_instruction(schema: type[BaseModel]) -> str:
    return (
        "\n\nRespond with ONE JSON object and nothing else. It must validate against "
        f"this JSON schema:\n{json.dumps(schema.model_json_schema(), sort_keys=True)}"
    )


def parse_json_as[T: BaseModel](text: str | None, schema: type[T]) -> T:
    if not text:
        raise LLMBadResponse("empty response")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    try:
        return schema.model_validate_json(cleaned)
    except ValidationError as exc:
        raise LLMBadResponse(
            f"response did not match {schema.__name__}: {exc.errors()[:2]}"
        ) from None


def _parse_tool_calls(raw_calls: list[dict] | None) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for i, raw in enumerate(raw_calls or []):
        fn = raw.get("function") or {}
        args_raw = fn.get("arguments")
        args: dict = {}
        err: str | None = None
        if isinstance(args_raw, dict):
            args = args_raw
        elif isinstance(args_raw, str) and args_raw.strip():
            try:
                parsed = json.loads(args_raw)
                if isinstance(parsed, dict):
                    args = parsed
                else:
                    err = "arguments must be a JSON object"
            except json.JSONDecodeError:
                err = "arguments were not valid JSON"
        calls.append(
            ToolCall(
                id=str(raw.get("id") or f"call_{i}"),
                name=str(fn.get("name") or ""),
                arguments=args,
                arguments_error=err,
            )
        )
    return calls


# --------------------------------------------------------------------------- key


def load_api_key() -> str | None:
    """MISTRAL_API_KEY from the environment, falling back to ./.env.

    python-dotenv is used without overriding real env vars. The value is
    returned, never printed.
    """
    key = os.environ.get("MISTRAL_API_KEY")
    if key:
        return key.strip() or None
    try:
        from dotenv import dotenv_values

        env_path = Path.cwd() / ".env"
        if env_path.exists():
            value = dotenv_values(env_path).get("MISTRAL_API_KEY")
            if value and value.strip():
                return value.strip()
    except Exception:  # noqa: BLE001 - a broken .env just means "no key"
        return None
    return None


# --------------------------------------------------------------------------- Mistral


class MistralClient:
    """Real client. One instance per model; shares a UsageMeter with others."""

    def __init__(
        self,
        model: str,
        meter: UsageMeter | None = None,
        api_key: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.model = model
        self.meter = meter or UsageMeter()
        self._api_key = api_key or load_api_key()
        if not self._api_key:
            raise LLMUnavailable("MISTRAL_API_KEY is not set")
        self._timeout = timeout
        self._retries = retries
        self._transport = transport
        self._sleep = sleep

    def __repr__(self) -> str:  # never include the key
        return f"MistralClient(model={self.model!r})"

    def _post(self, body: dict) -> dict:
        self.meter.check_budget()
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        last_error: LLMError | None = None
        for attempt in range(self._retries + 1):
            started = time.perf_counter()
            try:
                with httpx.Client(timeout=self._timeout, transport=self._transport) as http:
                    resp = http.post(MISTRAL_URL, json=body, headers=headers)
            except httpx.TimeoutException:
                raise LLMTimeout(f"{self.model} timed out after {self._timeout:.0f}s") from None
            except httpx.HTTPError as exc:
                # str(exc) for transport errors carries no headers; keep it short anyway.
                raise LLMError(f"network error talking to Mistral: {type(exc).__name__}") from None
            latency = time.perf_counter() - started

            if resp.status_code == 429 or resp.status_code >= 500:
                last_error = LLMHTTPError(resp.status_code, f"Mistral returned {resp.status_code}")
                if attempt < self._retries:
                    retry_after = resp.headers.get("retry-after")
                    try:
                        delay = min(float(retry_after), 10.0) if retry_after else 0.0
                    except ValueError:
                        delay = 0.0
                    self._sleep(max(delay, 1.0 * (2**attempt)))
                    continue
                raise last_error
            if resp.status_code >= 400:
                detail = resp.text[:300].replace(self._api_key, "***")
                raise LLMHTTPError(
                    resp.status_code, f"Mistral returned {resp.status_code}: {detail}"
                )
            try:
                data = resp.json()
            except ValueError:
                raise LLMBadResponse("Mistral returned non-JSON body") from None
            usage = data.get("usage") or {}
            self.meter.record(
                model=self.model,
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                latency_s=latency,
            )
            return data
        raise last_error or LLMError("unreachable")

    @staticmethod
    def _message(data: dict) -> dict:
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMBadResponse("response had no choices") from None

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system + json_instruction(schema)},
                {"role": "user", "content": user},
            ],
        }
        message = self._message(self._post(body))
        content = message.get("content")
        if isinstance(content, list):  # some models return content chunks
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        return parse_json_as(content, schema)

    def chat_with_tools(self, messages: list[dict], tools: list[ToolSpec]) -> AssistantTurn:
        body: dict[str, Any] = {"model": self.model, "temperature": 0, "messages": messages}
        if tools:
            body["tools"] = [t.to_api() for t in tools]
            body["tool_choice"] = "auto"
        message = self._message(self._post(body))
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        return AssistantTurn(
            content=content, tool_calls=_parse_tool_calls(message.get("tool_calls"))
        )


# --------------------------------------------------------------------------- Fake


class FakeClient:
    """Replays scripted responses, in order. For tests - never touches the network.

    `json_responses`: items for `complete_json` - a dict / JSON string /
    BaseModel (validated against the requested schema), or an Exception
    instance to raise.
    `tool_responses`: items for `chat_with_tools` - an AssistantTurn, a dict
    shaped like one, or an Exception.
    Every call is recorded in `.calls` and metered with fixed token counts,
    and the meter's budget is enforced exactly like the real client.
    """

    def __init__(
        self,
        json_responses: list[Any] | None = None,
        tool_responses: list[Any] | None = None,
        model: str = "fake-model",
        meter: UsageMeter | None = None,
        prompt_tokens: int = 100,
        completion_tokens: int = 20,
    ):
        self.model = model
        self.meter = meter or UsageMeter()
        self._json = list(json_responses or [])
        self._tools = list(tool_responses or [])
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self.calls: list[dict] = []

    def _tick(self) -> None:
        self.meter.check_budget()
        self.meter.record(
            model=self.model,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            latency_s=0.0,
        )

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        self.calls.append({"kind": "json", "system": system, "user": user})
        if not self._json:
            raise LLMBadResponse("FakeClient has no scripted json response left")
        item = self._json.pop(0)
        if isinstance(item, Exception):
            raise item
        self._tick()
        if isinstance(item, BaseModel):
            item = item.model_dump()
        text = item if isinstance(item, str) else json.dumps(item)
        return parse_json_as(text, schema)

    def chat_with_tools(self, messages: list[dict], tools: list[ToolSpec]) -> AssistantTurn:
        self.calls.append(
            {"kind": "tools", "messages": [dict(m) for m in messages], "tools": tools}
        )
        if not self._tools:
            raise LLMBadResponse("FakeClient has no scripted tool response left")
        item = self._tools.pop(0)
        if isinstance(item, Exception):
            raise item
        self._tick()
        if isinstance(item, dict):
            item = AssistantTurn.model_validate(item)
        return item


# --------------------------------------------------------------------------- caching


class CachingClient:
    """Wraps a client with the disk cache. Cache hits cost nothing and are
    counted separately on the meter (`cache_hits`)."""

    def __init__(self, inner: LLMClient, cache: DiskCache, prompt_version: str = ""):
        self.inner = inner
        self.cache = cache
        self.prompt_version = prompt_version

    @property
    def model(self) -> str:
        return self.inner.model

    @property
    def meter(self) -> UsageMeter:
        return self.inner.meter

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        key = cache_key(self.model, self.prompt_version, "json", schema.__name__, system, user)
        hit = self.cache.get(key)
        if hit is not None:
            try:
                result = schema.model_validate(hit)
                self.meter.record_cache_hit()
                return result
            except ValidationError:
                pass
        result = self.inner.complete_json(system, user, schema)
        self.cache.set(key, result.model_dump(mode="json"))
        return result

    def chat_with_tools(self, messages: list[dict], tools: list[ToolSpec]) -> AssistantTurn:
        key = cache_key(
            self.model,
            self.prompt_version,
            "tools",
            json.dumps(messages, sort_keys=True),
            json.dumps([t.model_dump() for t in tools], sort_keys=True),
        )
        hit = self.cache.get(key)
        if hit is not None:
            try:
                result = AssistantTurn.model_validate(hit)
                self.meter.record_cache_hit()
                return result
            except ValidationError:
                pass
        result = self.inner.chat_with_tools(messages, tools)
        self.cache.set(key, result.model_dump(mode="json"))
        return result


def make_client(
    model: str,
    meter: UsageMeter,
    cache_dir: str | Path | None = ".rankguard-cache",
    prompt_version: str = "",
) -> LLMClient:
    """Real Mistral client (+ disk cache). Raises LLMUnavailable with no key."""
    client: LLMClient = MistralClient(model=model, meter=meter)
    if cache_dir:
        client = CachingClient(client, DiskCache(cache_dir), prompt_version=prompt_version)
    return client
