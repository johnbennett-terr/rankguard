"""UsageMeter: per-run LLM totals (calls, tokens, estimated cost, latency) and
the per-run budget (max calls, max USD). Optionally appends every real call
to a JSONL spend ledger so spend can be capped across runs.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

# Estimated USD per 1M tokens (input, output). Estimates only - the
# providers' public price lists; unknown models are priced like mistral-large so the
# budget errs on the safe side.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "mistral-small-latest": (0.10, 0.30),
    "codestral-latest": (0.30, 0.90),
    "mistral-medium-latest": (0.40, 2.00),
    "mistral-large-latest": (2.00, 6.00),
    # Groq (list prices; the free tier bills nothing, the meter still estimates)
    "openai/gpt-oss-20b": (0.075, 0.30),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "fake-model": (1.00, 1.00),
}
_FALLBACK_PRICE = (2.00, 6.00)


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    price_in, price_out = PRICES_PER_MTOK.get(model, _FALLBACK_PRICE)
    return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000


class UsageSummary(BaseModel):
    calls: int = 0
    cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    by_model: dict[str, dict] = {}

    def line(self) -> str:
        return (
            f"LLM usage: {self.calls} calls ({self.cache_hits} cached), "
            f"{self.prompt_tokens}+{self.completion_tokens} tokens, "
            f"~${self.cost_usd:.4f}, {self.latency_s:.1f}s"
        )


class UsageMeter:
    def __init__(
        self,
        max_calls: int | None = None,
        max_cost_usd: float | None = None,
        ledger_path: str | Path | None = None,
        ledger_tag: str = "",
    ):
        self.max_calls = max_calls
        self.max_cost_usd = max_cost_usd
        self.ledger_path = Path(ledger_path) if ledger_path else None
        self.ledger_tag = ledger_tag
        self._lock = threading.Lock()
        self._s = UsageSummary()

    # -- budget -------------------------------------------------------------
    def check_budget(self) -> None:
        """Raise BudgetExceeded if one more call would break the per-run budget."""
        from rankguard.llm.client import BudgetExceeded

        with self._lock:
            if self.max_calls is not None and self._s.calls >= self.max_calls:
                raise BudgetExceeded(f"max_calls_per_run ({self.max_calls}) reached")
            if self.max_cost_usd is not None and self._s.cost_usd >= self.max_cost_usd:
                raise BudgetExceeded(f"max_cost_usd_per_run (${self.max_cost_usd:.2f}) reached")

    # -- recording ----------------------------------------------------------
    def record(
        self, model: str, prompt_tokens: int, completion_tokens: int, latency_s: float
    ) -> None:
        cost = estimate_cost(model, prompt_tokens, completion_tokens)
        with self._lock:
            s = self._s
            s.calls += 1
            s.prompt_tokens += prompt_tokens
            s.completion_tokens += completion_tokens
            s.cost_usd += cost
            s.latency_s += latency_s
            m = s.by_model.setdefault(
                model, {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}
            )
            m["calls"] += 1
            m["prompt_tokens"] += prompt_tokens
            m["completion_tokens"] += completion_tokens
            m["cost_usd"] += cost
        if self.ledger_path:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "ts": datetime.now(UTC).isoformat(),
                "tag": self.ledger_tag,
                "model": model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "cost_usd": round(cost, 6),
            }
            with self._lock, self.ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

    def record_cache_hit(self) -> None:
        with self._lock:
            self._s.cache_hits += 1

    # -- reading ------------------------------------------------------------
    def summary(self) -> UsageSummary:
        with self._lock:
            return self._s.model_copy(deep=True)

    @property
    def calls(self) -> int:
        return self._s.calls

    @property
    def cost_usd(self) -> float:
        return self._s.cost_usd


def ledger_total(path: str | Path) -> float:
    """Total estimated USD recorded in a spend ledger (0 if missing)."""
    p = Path(path)
    if not p.exists():
        return 0.0
    total = 0.0
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            total += float(json.loads(line).get("cost_usd", 0.0))
        except (ValueError, AttributeError):
            continue
    return total
