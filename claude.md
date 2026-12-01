# RankGuard

SEO regression detector for pull requests. Compares a production site with a
preview build, finds SEO-breaking changes, weights them by traffic, and
reports on the PR.

**Read docs/PLAN.md (what to build) and docs/TASKS.md (what to do next) before any work.
Log every session in docs/PROGRESS.md.**

## Decisions (settled - do not revisit without asking)
- Python 3.12 pinned via uv (`uv python pin 3.12`). The old .venv is Python 3.14; replace it.
- Typer CLI, httpx, selectolax, Pydantic v2. Playwright is optional (rendered-HTML checks only).
- MVP = CLI + GitHub Action. No hosted server, no GitHub App.
- Dev machine is Windows / PowerShell: no `make`. Every workflow is a Python script
  run with `uv run python scripts/<name>.py`. Makefile is optional sugar only.
- Fixture site: Next.js 14 in fixtures/site. Regressions are **git branches**
  `regression/<slug>`, each ONE commit on top of master's fixture baseline.
  Ground truth lives on master in fixtures/regressions/<slug>/expected.json.
- Rule ids are snake_case names (e.g. `canonical_changed`). Severities: critical / warning / info.
- Production domain for the fixture: https://fixture.rankguard.dev (single constant).
  Base host, head host and production domain all normalize to the same path space.
- LLM provider: **Groq** (changed 2026-12-01, see Round 3 below), key in `.env` as GROQ_API_KEY.
  Mistral (MISTRAL_API_KEY) stays available as an optional provider. Keys are never committed,
  never printed.
  LLM features are Phase 6-7 and are NOT part of the overnight run.
- No traffic data yet: Phase 5 uses a synthetic CSV.

## Architecture principles
- Deterministic rules first; LLM only for semantic judgment and root cause.
- Every rule is a pure function in rules/<rule_id>.py:
  (before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding].
- No I/O in rules. Snapshotting does I/O; rules only compare.
- The tool must work with no API key and no Playwright.

## Layout
src/rankguard/{cli.py, models.py, urls.py, diff.py, impact.py, config.py,
               snapshot/, rules/, report/, llm/, agent/}
fixtures/site/                 Next.js fixture site
fixtures/regressions/<slug>/   expected.json (+ README.md)
fixtures/traffic.csv           synthetic clicks per path
scripts/fixture.py             worktree / build / serve regression variants
scripts/eval.py                benchmark over all regressions
action/action.yml              composite GitHub Action
docs/                          PLAN.md, TASKS.md, PROGRESS.md, eval-results.md
tests/

## Commands
- uv sync
- uv run pytest
- uv run ruff check . ; uv run ruff format .
- uv run python scripts/fixture.py up <variant>      # baseline :3000, variant :3001
- uv run python scripts/fixture.py down
- uv run python scripts/eval.py                      # writes docs/eval-results.md
- uv run rankguard diff --base http://localhost:3000 --head http://localhost:3001

## Hard rules
- Never add a git remote. Never push. Never touch any git repo outside this folder.
- Never commit .env or print secret values.
- Never weaken a test or an expected.json to make something pass. If a fixture
  expectation looks wrong, write it up in PROGRESS.md under "Questions" and move on.
- Commit after every completed task: message `T<id>: <summary>`.
- Kill any dev servers you started before finishing a task.

## Status
See docs/TASKS.md checkboxes.

## Round 2 decisions (2026-11-30)
- Frontend = three static, self-contained HTML surfaces (no CDN, no build step):
  HTML report (report/html.py), eval dashboard (web/dashboard), playground (web/playground).
- Playground backend: FastAPI via `rankguard serve`. It fetches user-supplied URLs,
  so server/guard.py SSRF protections are mandatory and must not be relaxed
  except via RANKGUARD_ALLOW_PRIVATE=1 for local dev.
- LLM API keys (GROQ_API_KEY, MISTRAL_API_KEY) stay server-side only; never sent to the browser,
  logged, or returned.
- Hosting target for the playground: Render (deploy is done by the human).

## Round 3 decisions (2026-12-01)
- Provider switch: Mistral's free plan no longer includes API access (every call returned
  402 `billing_no_api_budget_configured`). Default provider is now **Groq** (free tier,
  OpenAI-compatible API at https://api.groq.com/openai/v1, key GROQ_API_KEY). `llm.provider`
  in rankguard.yml selects `groq` (default) or `mistral`; both share one OpenAI-compatible
  client (`llm/client.py`), MistralClient is kept as an optional provider.
- Models: judge = `openai/gpt-oss-20b` (reasoning_effort low), agent = `openai/gpt-oss-120b`
  (reasoning_effort medium), fallback = `qwen/qwen3.8-27b`. They are reasoning models:
  `max_completion_tokens` leaves room for reasoning + answer (judge 4096, agent 8192 per turn),
  and an empty answer is retried like a 429. 429s back off honouring Retry-After (<= 30 s).
- Same secret rules as before apply to GROQ_API_KEY (never printed, logged, returned, committed).
