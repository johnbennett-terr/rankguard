"""Real provider smoke tests. Excluded by default; run with `uv run pytest -m llm -s`.

Uses llm.provider from rankguard.yml (Groq by default). Verifies structured
JSON output on the judge model and tool calling on the agent model, with
the configured reasoning effort / token budget, and prints token usage
(never the key). Every call is appended to .work/llm-spend.jsonl so the
round's spend cap can be enforced across runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from rankguard.config import load_config
from rankguard.llm.client import make_client, provider_key_available
from rankguard.llm.usage import UsageMeter, ledger_total

REPO_ROOT = Path(__file__).parent.parent
LEDGER = REPO_ROOT / ".work" / "llm-spend.jsonl"
ROUND_CAP_USD = 3.0

pytestmark = pytest.mark.llm


class Verdict(BaseModel):
    verdict: str
    new_severity: str
    rationale: str


@pytest.fixture(scope="module")
def cfg():
    cfg = load_config(REPO_ROOT / "rankguard.yml")
    if not provider_key_available(cfg.llm.provider):
        pytest.skip(f"no API key for provider {cfg.llm.provider}")
    if ledger_total(LEDGER) > ROUND_CAP_USD:
        pytest.skip("round spend cap reached")
    return cfg


def _client(cfg, model, effort, max_tokens, tag):
    meter = UsageMeter(max_calls=6, ledger_path=LEDGER, ledger_tag=tag)
    client = make_client(
        model,
        meter,
        cache_dir=None,
        provider=cfg.llm.provider,
        reasoning_effort=effort,
        max_tokens=max_tokens,
    )
    return client, meter


def test_judge_model_structured_json(cfg):
    client, meter = _client(
        cfg, cfg.llm.judge_model, cfg.llm.judge_reasoning_effort, cfg.llm.judge_max_tokens, "smoke"
    )
    out = client.complete_json(
        "You rate SEO changes. verdict is keep|downgrade|escalate; new_severity is "
        "critical|warning|info.",
        'A product page title changed from "Widget B | Acme" to "Shop Now | Acme". '
        "Default severity: warning.",
        Verdict,
    )
    # ASCII only: the Windows console is cp1252 and models emit Unicode punctuation
    print(
        f"\n{cfg.llm.provider}/{cfg.llm.judge_model}: {meter.summary().line()} "
        f"-> {out.verdict}/{out.new_severity}"
    )
    assert out.verdict in ("keep", "downgrade", "escalate")
    assert out.new_severity in ("critical", "warning", "info")


def test_agent_model_tool_call(cfg):
    from rankguard.llm.client import ToolSpec

    client, meter = _client(
        cfg,
        cfg.llm.agent_model,
        cfg.llm.agent_reasoning_effort,
        cfg.llm.agent_max_tokens_per_turn,
        "smoke",
    )
    tool = ToolSpec(
        name="read_file",
        description="Read a file from the repository.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    )
    turn = client.chat_with_tools(
        [{"role": "user", "content": "Read the file app/page.js using the read_file tool."}],
        [tool],
    )
    print(f"\n{cfg.llm.provider}/{cfg.llm.agent_model}: {meter.summary().line()}")
    assert turn.tool_calls and turn.tool_calls[0].name == "read_file"
    assert turn.tool_calls[0].arguments.get("path", "").endswith("page.js")


def test_fallback_model_structured_json(cfg):
    client, meter = _client(cfg, cfg.llm.fallback_model, None, cfg.llm.judge_max_tokens, "smoke")
    out = client.complete_json(
        "Answer in JSON.",
        'Return {"verdict": "keep", "new_severity": "info", "rationale": "ok"}.',
        Verdict,
    )
    print(f"\n{cfg.llm.provider}/{cfg.llm.fallback_model}: {meter.summary().line()}")
    assert out.verdict == "keep"
