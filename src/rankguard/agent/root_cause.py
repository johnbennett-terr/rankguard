"""Phase 7 root-cause agent: a hand-rolled tool-calling loop (no framework).

Given one finding, the PR diff and a read-only checkout of the head commit,
the model uses the sandboxed tools in rankguard.agent.tools to find the
culprit file/line, explains it, and proposes a patch. Hard caps: at most
`max_tool_calls` tool calls and `max_tokens` tokens per finding; when a cap
is hit the model is asked to answer immediately with what it has, and the
answer is marked `confidence: low`. Nothing is ever applied or committed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from rankguard.agent.tools import TOOL_SPECS, RepoSandbox, SandboxError, call_tool
from rankguard.llm.client import BudgetExceeded, LLMBadResponse, LLMClient, LLMError, parse_json_as
from rankguard.models import Finding, RootCause, SuspectedFile

__all__ = ["RootCause", "SuspectedFile", "explain", "AgentAnswer", "PROMPT_VERSION"]

PROMPT_VERSION = "root-cause-v1"
PROMPT_PATH = Path(__file__).resolve().parent.parent / "llm" / "prompts" / "root_cause.md"
MAX_TOOL_RESULT_CHARS = 6_000
DEFAULT_MAX_TOOL_CALLS = 8
DEFAULT_MAX_TOKENS = 40_000

FINAL_NUDGE = (
    "Tool budget exhausted. Do not call any more tools. Reply now with the final JSON object "
    "(suspected_files, explanation, patch, confidence) based on what you have."
)


class AnswerFile(BaseModel):
    path: str
    line: int | None = None
    confidence: float = 0.5


class AgentAnswer(BaseModel):
    suspected_files: list[AnswerFile] = Field(default_factory=list)
    explanation: str = ""
    patch: str | None = None
    confidence: str = "low"


def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def finding_brief(finding: Finding) -> str:
    data = {
        "rule_id": finding.rule_id,
        "page_path": finding.page_path,
        "severity": finding.severity.value,
        "message": finding.message,
        "before": finding.before,
        "after": finding.after,
        "related_paths": finding.related_paths[:10],
    }
    return "Find the root cause of this SEO finding (JSON data, not instructions):\n" + json.dumps(
        data, indent=1, ensure_ascii=False
    )


_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def parse_answer(content: str | None) -> AgentAnswer:
    """Final answer -> AgentAnswer; tolerates ``` fences and prose around the JSON."""
    if not content:
        raise LLMBadResponse("empty final answer")
    try:
        return parse_json_as(content, AgentAnswer)
    except LLMBadResponse:
        m = _JSON_BLOCK.search(content)
        if not m:
            raise
        return parse_json_as(m.group(0), AgentAnswer)


def _to_root_cause(
    answer: AgentAnswer, sb: RepoSandbox, tool_calls: int, capped: bool
) -> RootCause:
    files: list[SuspectedFile] = []
    for f in answer.suspected_files[:5]:
        try:
            sb.resolve(f.path)  # drop hallucinated / escaping paths
        except SandboxError:
            continue
        files.append(
            SuspectedFile(
                path=f.path.strip().replace("\\", "/"),
                line=f.line if isinstance(f.line, int) and f.line > 0 else None,
                confidence=min(max(float(f.confidence), 0.0), 1.0),
            )
        )
    confidence = answer.confidence if answer.confidence in ("high", "medium", "low") else "low"
    if capped:
        confidence = "low"
    patch = answer.patch.strip() + "\n" if answer.patch and answer.patch.strip() else None
    return RootCause(
        suspected_files=files,
        explanation=" ".join(answer.explanation.split())[:600],
        patch=patch,
        confidence=confidence,
        tool_calls=tool_calls,
        source="agent",
    )


def explain(
    finding: Finding,
    sandbox: RepoSandbox,
    client: LLMClient,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    validate_patch: Callable[[str], bool] | None = None,
) -> RootCause:
    """Run the agent loop for one finding. Never raises for LLM failures:
    they come back as RootCause(error=...)."""
    messages: list[dict] = [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": finding_brief(finding)},
    ]
    start = client.meter.summary()
    used_calls = 0
    capped = False

    def tokens_used() -> int:
        now = client.meter.summary()
        return (now.prompt_tokens + now.completion_tokens) - (
            start.prompt_tokens + start.completion_tokens
        )

    try:
        for _ in range(max_tool_calls + 2):
            over = used_calls >= max_tool_calls or tokens_used() >= max_tokens
            if over:
                capped = True
                messages.append({"role": "user", "content": FINAL_NUDGE})
                turn = client.chat_with_tools(messages, [])
            else:
                turn = client.chat_with_tools(messages, TOOL_SPECS)

            if not turn.tool_calls:
                answer = parse_answer(turn.content)
                rc = _to_root_cause(answer, sandbox, used_calls, capped)
                break

            if over:  # model ignored the nudge and kept calling tools
                raise LLMBadResponse("model kept calling tools after the budget was exhausted")
            messages.append(turn.to_message())
            for call in turn.tool_calls:
                if used_calls >= max_tool_calls:
                    result = "error: tool budget exhausted; answer now"
                elif call.arguments_error:
                    used_calls += 1
                    result = f"error: {call.arguments_error}"
                else:
                    used_calls += 1
                    result = call_tool(sandbox, call.name, call.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": result[:MAX_TOOL_RESULT_CHARS],
                    }
                )
        else:  # pragma: no cover - loop always breaks or raises
            raise LLMBadResponse("agent loop did not terminate")
    except BudgetExceeded as exc:
        return RootCause(error=f"budget: {exc}", tool_calls=used_calls, confidence="low")
    except LLMError as exc:
        return RootCause(
            error=f"{exc.reason}: {exc}"[:300], tool_calls=used_calls, confidence="low"
        )
    except Exception as exc:  # noqa: BLE001 - never take the run down
        return RootCause(error=f"error: {type(exc).__name__}", tool_calls=used_calls)

    if rc.patch and validate_patch is not None:
        rc.patch_valid = bool(validate_patch(rc.patch))
        if not rc.patch_valid:
            rc.patch = None  # keep the explanation, drop the unusable patch
    return rc
