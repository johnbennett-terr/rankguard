# RankGuard

SEO regression detector for pull requests. RankGuard crawls a production
site and a preview deployment, diffs them page-by-page and site-wide, and
reports SEO-breaking changes — removed titles, newly-added `noindex`,
broken canonicals, lost structured data, content that only renders after
client-side JS, broken internal links, and more — weighted by how much
traffic a page actually gets.

Deterministic rules do all the detection; there is no LLM in the loop and
no API key required. The tool works fully offline against two already-captured
snapshots, or live against two running URLs.

## Quickstart (PowerShell)

```powershell
# One-time setup
uv python pin 3.12
uv sync

# Bring up a baseline (fixtures/site on master) and one regression variant
uv run python scripts/fixture.py up title-removed

# Compare them
uv run rankguard diff --base http://localhost:3000 --head http://localhost:3001

# Tear the servers back down
uv run python scripts/fixture.py down
```

`rankguard diff` exits `1` if any finding meets `--fail-on` (default
`critical`), `0` otherwise — the same contract the GitHub Action uses.

For offline use (CI, tests, or comparing two already-captured snapshots
with no servers running):

```powershell
uv run rankguard snapshot http://localhost:3000 -o base.json
uv run rankguard snapshot http://localhost:3001 -o head.json
uv run rankguard diff-snapshots base.json head.json --json out.json --md out.md
```

## How it works

1. **Snapshot** (`rankguard snapshot`): crawls a site (sitemap.xml ∪ a BFS
   link crawl, depth 3, up to 200 pages) and parses every page's title,
   meta description, canonical, robots directives, headings, JSON-LD,
   hreflang, internal links, redirect chain, and word count into a
   `SiteSnapshot`.
2. **Diff** (`rankguard diff` / `diff-snapshots`): pairs base and head pages
   by normalized path and runs every rule in `src/rankguard/rules/` against
   each pair, plus three site-level rules (broken links, lost inlinks,
   newly-blocked robots.txt paths) once over the whole crawl.
3. **Impact** (`--traffic`, optional): reweights findings by a
   `path,clicks,impressions` CSV — critical findings on near-zero-traffic
   pages become warnings, warnings on high-traffic pages become critical.
4. **Report**: a Rich table in the terminal, plus optional JSON, Markdown,
   and self-contained HTML output (`--json`/`--md`/`--html`). The HTML
   report (`report/html.py`) is a single offline-viewable file with
   severity/rule filters, free-text search, and a word-level before/after
   diff — open it directly in a browser, no server needed.

Adding a new rule is just dropping a `rules/<rule_id>.py` file with a
`RULE_ID`, optional `SCOPE` (`"page"`, default, or `"site"`), and a `check`
function — `rules/registry.py` discovers it automatically.

## GitHub Action

`action/action.yml` is a composite action usable from any repo (it
installs RankGuard as a `uv tool` from its own checkout — not `uv sync` —
specifically so it isn't tied to running inside RankGuard's own project).
On every run it:

- Runs `rankguard diff` and writes `rankguard-report.json`,
  `rankguard-report.md`, and `rankguard-report.html`.
- Uploads `rankguard-report.html` as a build artifact
  (`actions/upload-artifact`), downloadable from the run's **Artifacts**
  section.
- Posts (or updates, matching on the `<!-- rankguard -->` marker) a PR
  comment with the Markdown report plus a link to that run — click
  through to the Artifacts section for the full interactive HTML report.
- Fails the job if any finding meets `fail-on` (default `critical`).

Every `inputs.*` value is passed to the shell via `env:`, never inlined
into a `run:` script, so a malicious PR title or branch name used as an
input can't inject shell commands. See `.github/workflows/example.yml`
for a full consumer workflow (builds the PR's base and head commits,
serves both, then calls this action).

## Commands

| Command | What it does |
|---|---|
| `uv sync` | Install dependencies |
| `uv run pytest` | Run the test suite (no servers needed) |
| `uv run pytest -m live` | Run the full eval against real fixture servers |
| `uv run ruff check .` / `ruff format .` | Lint / format |
| `uv run python scripts/fixture.py up <variant>` | Serve baseline (:3000) + a regression/control variant (:3001) |
| `uv run python scripts/fixture.py down` | Stop them |
| `uv run python scripts/fixture.py check` | Build every known variant, report failures |
| `uv run python scripts/eval.py` | Benchmark every rule against all 16 fixture branches, write `docs/eval-results.md` + append to `docs/eval-history.jsonl` |
| `uv run python scripts/build_dashboard.py` | Render `web/dashboard/index.html` from `docs/eval-history.jsonl` |
| `uv run python scripts/build_demo.py` | Rebuild `web/demo/*.json` (precomputed per-branch findings+html) |
| `uv run rankguard diff --base URL --head URL [--html out.html]` | Live diff |
| `uv run rankguard diff-snapshots base.json head.json` | Offline diff |
| `uv run rankguard snapshot URL -o out.json` | Capture one `SiteSnapshot` |
| `uv run rankguard serve [--host] [--port]` | Run the playground web app |

## The fixture site and eval

`fixtures/site/` is a small Next.js site used as ground truth. Each
regression or control is a single-commit git branch (`regression/<slug>`)
off `master`, with its expected findings recorded in
`fixtures/regressions/<slug>/expected.json`. `scripts/eval.py` builds every
branch, serves each against the baseline, runs the real diff pipeline, and
checks recall/false-positives against that ground truth.

Latest results (see `docs/eval-results.md` for the full per-branch table):

| Metric | Value |
|---|---|
| Recall | 16/16 (100%) |
| False positives | 0 |
| Precision | 107% |

Recall and false positives are the project's actual targets and both hit
100%/0. Precision reads above 100% for one specific, non-bug reason:
`control-intended-title`'s one expected finding is itself `info`-severity
(a labeled, intentional SEO change), so it counts toward the numerator
(matched) but is excluded from the denominator (which is non-info findings
by definition) — see `docs/PROGRESS.md` under "Questions" for the full
writeup, including the earlier (pre-Phase-10) `broken-internal-link`
cascading-findings issue that `internal_link_broken`'s per-target grouping
and `status_code_changed`'s content-rule short-circuit fixed.

## Playground, HTML reports, and the eval dashboard

Three self-contained, offline-viewable HTML surfaces, each a single file
with inline CSS/JS and no CDN dependency:

- **HTML report** (`rankguard diff ... --html out.html`): severity/rule
  filters, free-text search, word-level before/after diffs, and
  collapsible `related_paths` for findings that fold multiple linking
  pages into one row.
- **Eval dashboard** (`scripts/build_dashboard.py` -> `web/dashboard/index.html`):
  recall/precision/FP summary cards, per-branch and per-rule coverage
  tables, and recall/precision-over-time charts (inline SVG) from
  `docs/eval-history.jsonl`.
- **Playground** (`rankguard serve`, `web/playground/index.html`): paste a
  production URL and a preview URL and get a report in a sandboxed
  iframe, or pick a precomputed demo regression from the dropdown with no
  live crawling at all.

```powershell
uv run rankguard serve --host 127.0.0.1 --port 8000
# then open http://127.0.0.1:8000/ (playground) or /dashboard
```

The playground fetches user-supplied URLs, so it's guarded by
`src/rankguard/server/guard.py`: only http/https on ports 80/443, DNS
resolved and checked against loopback/private/link-local (including the
169.254.169.254 cloud-metadata address)/multicast/reserved ranges on
*every* redirect hop (not just the initial URL), a 2MB-per-response /
25-page-per-side / 45-second-per-job budget, 5 jobs/hour/IP rate limiting,
2 concurrent jobs, and a requirement that base and head share a domain (or
one is a recognized preview host like `*.vercel.app`). Set
`RANKGUARD_ALLOW_PRIVATE=1` to disable the IP/port restrictions for local
dev against `localhost` fixture servers — never set this in a deployed
environment reachable by anyone else.

## Deploy to Render

```powershell
docker build -t rankguard .
docker run -p 8000:8000 rankguard
```

The `Dockerfile` installs via `uv sync --frozen` and runs `rankguard serve
--host 0.0.0.0 --port $PORT`. To deploy on [Render](https://render.com):

1. New **Web Service** -> connect this repo -> environment: **Docker**.
2. Render sets `$PORT` automatically; no other required config.
3. Optional: set `MISTRAL_API_KEY` in Render's environment variables once
   Phase 6 (LLM semantic judge) is wired up — the key stays server-side
   only and is never returned in any response (`/healthz` reports
   `llm: available`/`unavailable`, never the key itself).
4. Render's free tier suits this app's workload (crawls cap at 45s per
   job); it's a better fit than serverless platforms with shorter
   per-invocation time limits.

## Project layout

```
src/rankguard/
  cli.py            Typer CLI: snapshot, diff, diff-snapshots, serve
  models.py         PageSnapshot, SiteSnapshot, Finding, DiffContext
  urls.py           to_path(): URL -> site-relative path normalization
  diff.py           pairs pages, runs rules, applies label downgrades/folding
  impact.py         traffic-based severity reweighting
  config.py         rankguard.yml loading + ignore_paths/ignore_rules
  snapshot/         capture.py (I/O: httpx, optional Playwright), parser.py (pure)
  rules/            one file per rule_id, auto-discovered by registry.py
  report/           markdown.py and html.py (+ templates/) render the two report formats
  server/           guard.py (SSRF protections), safe_capture.py, app.py (FastAPI)
  llm/, agent/       Phase 6/7 stubs — not wired to any LLM yet
fixtures/
  site/             the Next.js fixture site
  regressions/      one dir per branch, each with expected.json
  traffic.csv       synthetic clicks/impressions per path
  paths.txt         every known fixture route (covers routes no crawl would find, e.g. a redirect)
web/
  dashboard/        built eval dashboard (committed)
  demo/             precomputed per-branch findings+html (committed, no crawling needed)
  playground/       the playground frontend
scripts/
  fixture.py        worktree-based build/serve for every branch
  eval.py           the benchmark harness described above, also writes docs/eval-history.jsonl
  build_dashboard.py, build_demo.py   render the two committed web/ surfaces above
action/action.yml   composite GitHub Action
.github/workflows/example.yml   example consumer workflow (reference only)
Dockerfile, .dockerignore   playground deploy image (see "Deploy to Render" above)
```

## Status

Phases 1-8 (overnight run) and Round 2's Phases 10-13 of `docs/PLAN.md`
are complete (see `docs/TASKS.md` for the checklist and
`docs/PROGRESS.md` for the full session log). Phases 6-7 (LLM semantic
judge, root-cause agent) are deliberately left as stubs — no LLM API key
is required to use RankGuard today, and those phases are meant to be
designed interactively with a human rather than built overnight.
