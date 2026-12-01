# Phases 6-7 - The agentic layer

Status: APPROVED 2026-12-01 (defaults accepted). **Provider changed to Groq on
2026-12-01 - see "Provider" below; Mistral remains an optional provider.**

Original status: DRAFT for human review. Decisions marked **[DECIDE]** need sign-off
before implementation; defaults are given so work can start if approved as-is.

The deterministic pipeline (Phases 1-5) answers *"what changed?"*.
Phases 6-7 answer the two questions rules cannot:

| Phase | Question | Component |
|---|---|---|
| 6 | *Does this change actually matter?* | LLM semantic judge |
| 7 | *Which line of the PR caused it, and how do I fix it?* | Root-cause agent |

Both are optional (`--llm`, `--explain`), and RankGuard must keep working
with no API key: every LLM failure degrades to the Phase 1-5 output.

---

## Shared foundation

### LLM client (`src/rankguard/llm/client.py`)
```python
class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel: ...
    def chat_with_tools(self, messages: list[dict], tools: list[ToolSpec]) -> AssistantTurn: ...
```
- **Provider (changed 2026-12-01):** `GroqClient` is the default
  (`llm.provider: groq`, `GROQ_API_KEY`, OpenAI-compatible API at
  `https://api.groq.com/openai/v1`); Mistral's free plan no longer includes
  API access. Both share one OpenAI-compatible client. The Groq models are
  reasoning models: `reasoning_effort` per role (judge low, agent medium),
  `max_completion_tokens` sized for reasoning + answer, empty answers
  retried, 429s retried with backoff honouring Retry-After (free-tier
  rate limits).
- `MistralClient` (optional, `llm.provider: mistral`): reads `MISTRAL_API_KEY` from env/.env; temperature 0;
  JSON mode for structured output; 30 s timeout; 2 retries with backoff on
  429/5xx; records tokens in and out per call.
- `FakeClient`: replays scripted responses. **All unit tests use it** - no
  test may call the real API. Live runs are behind `pytest -m llm`.
- `UsageMeter`: per-run totals (calls, tokens, estimated cost, latency).
  Printed at the end of the run and written into JSON/HTML reports.

### Models **[DECIDE]**
| Use | Default | Why |
|---|---|---|
| Judge (Phase 6) | `openai/gpt-oss-20b` (Groq, reasoning_effort low) | Short, classification-style calls; free tier |
| Root-cause agent (Phase 7) | `openai/gpt-oss-120b` (Groq, reasoning_effort medium) | Stronger model for reading JSX/TS, tool calling and writing diffs |
| Fallback for both | `qwen/qwen3.8-27b` (Groq) | Behind `--llm-model`, for comparison runs |

Superseded Mistral defaults (still usable with `llm.provider: mistral`):
judge `mistral-small-latest`, agent `codestral-latest`, fallback `mistral-large-latest`.

Model ids live in `rankguard.yml` (`llm.judge_model`, `llm.agent_model`),
never hard-coded in logic.

### Budget and caching
- `llm.max_calls_per_run` (default 30) and `llm.max_cost_usd_per_run`
  (default 0.50). When hit: stop calling, mark remaining findings
  `llm_skipped: budget`, continue deterministically.
- Disk cache in `.rankguard-cache/` keyed by
  `sha256(model + prompt_version + inputs)`. Re-running the same PR costs nothing.
- Prompts live in `src/rankguard/llm/prompts/*.md` with a `PROMPT_VERSION`
  constant; bumping it invalidates the cache.

### Secret handling
Same rules as the playground: the key is never logged, never written to
reports, never sent to the browser. Existing secret-leak test extended
to cover CLI output and HTML reports.

---

## Phase 6 - LLM semantic judge

### Scope: only judge what rules genuinely cannot decide
Rules report *facts* ("the title text changed"). Some facts are always bad
(noindex, 404, robots block) and need no judgment. Others depend on meaning.

| Judgeable (sent to LLM) | Never judged (facts are decisive) |
|---|---|
| `title_changed` (text changed, not removed) | `robots_meta_changed`, `robots_txt_blocked` |
| `meta_description_changed` (text changed) | `status_code_changed`, `redirect_changed` |
| `heading_changed` (H1 text changed) | `canonical_changed`, `hreflang_*` |
| `content_loss` in the ambiguous band (30-70% drop) | `structured_data_changed` (invalid JSON / required field) |
| | `internal_link_broken`, `internal_links_lost` |

Rules mark candidates with a new field `Finding.judgeable: bool`. The
judge never sees anything else - a hard guardrail, enforced in code, not prompt.

### Judge contract
Input (per finding): rule, page path, before/after values, page context
(title, H1, first ~300 words before and after), the page's traffic if known.

Output (`JudgeVerdict`, structured JSON):
```json
{
  "verdict": "keep | downgrade | escalate",
  "new_severity": "critical | warning | info",
  "intent_preserved": true,
  "keywords_lost": ["sports injury"],
  "rationale": "<= 2 sentences, shown in the report"
}
```

**[DECIDE] Can the judge dismiss a finding entirely?**
Default: **no**. The judge can downgrade to `info` at most; the finding stays
visible with the judge's rationale. Rationale: a silent false negative is the
worst failure for a regression guard; an extra info row costs nothing.

### Behaviour
- Runs after diff + impact, before reporting. One call per judgeable finding
  (batched up to 5 findings per call if on the same page).
- On parse failure, timeout or budget stop: finding unchanged, tagged
  `judge: unavailable`.
- Reports show the verdict badge and rationale next to the finding.

### Judge benchmark (new fixture branches)
The current 16 branches have almost no judgeable cases. Add 6 branches, each
one commit, with expected **post-judge** severity:

| Branch | Change | Expected after judge |
|---|---|---|
| `judge-title-reworded` | "Widget A - Durable Everyday Widget" -> "Widget A: The Durable Widget for Every Day" | info (intent kept) |
| `judge-title-keyword-lost` | Product title loses its product name, becomes "Shop Now" | critical |
| `judge-meta-rewrite-ok` | Meta description rephrased, same facts | info |
| `judge-meta-wrong-product` | Meta description copy-pasted from another product | warning or critical |
| `judge-content-boilerplate-trim` | Post loses ~40% of words, all of it repeated boilerplate | info |
| `judge-content-substance-cut` | Post loses ~40% of words, the key how-to steps | warning or critical |

### Judge metrics (in eval + dashboard)
- **Verdict accuracy** against the 6 judge branches' expected severity.
- **No regression on the original 16:** recall stays 16/16 (guardrail check).
- **Consistency:** run the judge 3 times per case; report the agreement rate.
  (Temperature 0 is not a determinism guarantee - measure it.)
- Calls, tokens, cost and latency per eval run.

---

## Phase 7 - Root-cause agent

### What it does
For each critical/warning finding (or a chosen one): read the PR's diff and
the repo, find the file and line that caused the finding, explain it in one
or two sentences, and propose a minimal patch. It never applies or commits
anything.

### Inputs
- The finding (+ before/after page snapshots).
- `diff_text`: `git diff <base>...<head>` of the PR.
- `repo_path`: read-only checkout of the head commit.

### Tools (function calling, all read-only, all sandboxed to `repo_path`)
| Tool | Purpose |
|---|---|
| `list_changed_files()` | Files in the PR diff, with +/- line counts |
| `get_file_diff(path)` | The diff hunk(s) for one file |
| `read_file(path, start, end)` | Max 200 lines per call |
| `grep_repo(pattern, glob)` | Regex search, max 50 matches |
| `map_route(page_path)` | Next.js App Router mapping: URL -> candidate files (page, layout chain, route handlers, `next.config.js`, `robots.js`, `sitemap.js`) |
| `get_snapshot(page_path, side, field)` | The crawled value on base or head (e.g. the canonical tag) |

Paths are resolved and rejected if they escape `repo_path`. No shell, no
network except the configured LLM provider's API.

`map_route` is deterministic code and the agent's strongest hint;
framework support starts with Next.js App Router only **[DECIDE]**.

### Loop
Hand-rolled tool-calling loop (no framework) **[DECIDE: vs LangGraph]**:
max 8 tool calls, max 40k tokens per finding, then it must answer with
whatever it has (`confidence: low`).

### Output (`RootCause`, extends the current stub)
```json
{
  "suspected_files": [{"path": "...", "line": 42, "confidence": 0.8}],
  "explanation": "The canonical is now built from products[0] instead of params.slug.",
  "patch": "unified diff or null",
  "confidence": "high | medium | low",
  "tool_calls": 5
}
```

### Patch validation (makes the output trustworthy)
1. `git apply --check` against the head checkout. Fails -> `patch: null`,
   keep the explanation.
2. In the eval only: apply the patch in a temporary worktree, rebuild the
   fixture, re-run `rankguard diff`, record whether the finding disappeared
   and whether new findings appeared.

### Deterministic baseline (build first)
`agent/baseline.py`: rank changed files by `map_route` overlap and by whether
the diff hunk touches the finding's field (e.g. "canonical", "robots",
"title"). No LLM. The agent must beat this baseline to justify its cost;
both appear side by side in the eval.

### Phase 7 metrics
Using `culprit_files` from all 16 (+6 judge) expected.json files:
- **Top-1 / top-3 file accuracy** - agent vs baseline.
- **Patch apply rate** (`git apply --check` passes).
- **Patch fix rate** - finding gone after applying, no new findings.
- Tool calls, tokens, cost, latency per finding.

---

## Integration
- CLI: `--llm` (judge), `--explain` (root cause; needs `--repo` and
  `--diff-base <ref>`), `--llm-model`, `--max-llm-cost`.
- Reports: judge badge + rationale; "Likely cause" section with file:line
  links, explanation and the patch in a collapsible diff block.
- GitHub Action: inputs `llm: true|false`, `explain: true|false`; secret
  `GROQ_API_KEY` (or `MISTRAL_API_KEY`) passed via `env`. Single-file patches posted as GitHub
  suggestion blocks.
- Playground **[DECIDE]**: default = demo mode shows precomputed judge and
  root-cause results; live `/api/diff` runs the judge only (no repo exists
  for root cause), capped at 5 calls per job.
- Dashboard: new cards for judge accuracy, top-1 root-cause accuracy,
  patch fix rate and cost per run.

---

## Task breakdown (to copy into TASKS.md once approved)

### Phase 6
- **T6.1** LLMClient protocol, GroqClient (default) + MistralClient, FakeClient, UsageMeter, cache, budget. Unit tests with FakeClient only.
- **T6.2** `Finding.judgeable` + rules mark candidates; guardrail test that non-judgeable findings never reach the judge.
- **T6.3** Judge prompt + `JudgeVerdict` schema + judge integration (`--llm`), report rendering.
- **T6.4** 6 judge fixture branches + expected.json (`expected_after_judge`).
- **T6.5** Eval: judge accuracy, consistency (3 runs), cost; dashboard cards. Live run behind `-m llm`.

### Phase 7
- **T7.1** Read-only tool layer + path sandbox + `map_route` (Next.js App Router), with tests incl. path-escape attempts.
- **T7.2** Deterministic baseline ranker + eval of top-1/top-3 on all branches.
- **T7.3** Agent loop with provider tool calling (Groq by default), step/token caps, `RootCause` output; FakeClient tests with scripted tool sequences.
- **T7.4** Patch validation (`git apply --check`) + eval apply/fix rate via temporary worktrees.
- **T7.5** CLI `--explain`, report sections, Action inputs, PR suggestion blocks.
- **T7.6** Eval + dashboard: agent vs baseline, cost per finding.

### Done for the whole layer
- Recall on the original 16 stays 16/16, with and without `--llm`.
- Judge accuracy >= 5/6 on the judge branches.
- Root-cause top-1 accuracy beats the baseline; patch fix rate reported.
- No test calls the real API; `pytest -m llm` exercises it on demand.
- Total eval cost per full run printed and under $1.
