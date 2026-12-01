"""Real Mistral API smoke tests. Excluded by default; run with `uv run pytest -m llm -s`.

One tiny call to each configured model; prints token usage (never the key).
Every call is appended to .work/llm-spend.jsonl so the round's spend cap
can be enforced across runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from rankguard.config import load_config
from rankguard.llm.client import MistralClient, ToolSpec, load_api_key
from rankguard.llm.usage import UsageMeter, ledger_total

REPO_ROOT = Path(__file__).parent.parent
LEDGER = REPO_ROOT / ".work" / "llm-spend.jsonl"
ROUND_CAP_USD = 3.0

pytestmark = pytest.mark.llm


class Pong(BaseModel):
    reply: str


@pytest.fixture(scope="module")
def cfg():
    if not load_api_key():
        pytest.skip("MISTRAL_API_KEY not set")
    if ledger_total(LEDGER) > ROUND_CAP_USD:
        pytest.skip("round spend cap reached")
    return load_config(REPO_ROOT / "rankguard.yml")


def test_judge_model_complete_json(cfg):
    meter = UsageMeter(max_calls=1, ledger_path=LEDGER, ledger_tag="smoke")
    client = MistralClient(model=cfg.llm.judge_model, meter=meter)
    out = client.complete_json("You answer tersely.", 'Return {"reply": "pong"}.', Pong)
    print(f"\n{cfg.llm.judge_model}: {meter.summary().line()}")
    assert out.reply.lower().startswith("pong")


def test_agent_model_tool_call(cfg):
    meter = UsageMeter(max_calls=1, ledger_path=LEDGER, ledger_tag="smoke")
    client = MistralClient(model=cfg.llm.agent_model, meter=meter)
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
        [{"role": "user", "content": "Read the file app/page.js using the tool."}], [tool]
    )
    print(f"\n{cfg.llm.agent_model}: {meter.summary().line()}")
    assert turn.tool_calls and turn.tool_calls[0].name == "read_file"
