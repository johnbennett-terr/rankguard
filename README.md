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
| `uv run python scripts/eval.py` | Benchmark every rule against all 16 fixture branches, write `docs/eval-results.md` |
| `uv run rankguard diff --base URL --head URL` | Live diff |
| `uv run rankguard diff-snapshots base.json head.json` | Offline diff |
| `uv run rankguard snapshot URL -o out.json` | Capture one `SiteSnapshot` |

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
| Recall | 15/15 (100%) |
| False positives | 0 |
| Precision | 39% |

Recall and false positives are the project's actual targets and both hit
100%/0. Precision is lower than it looks because of one specific, expected
case: the `broken-internal-link` fixture puts the broken link in a footer
that's shared by every page, so `internal_link_broken` correctly fires on
every page that links through it — those are all true positives, just not
ones `expected.json` happens to enumerate individually, so they count
against precision's denominator without being wrong. See
`docs/PROGRESS.md` under "Questions" for the full writeup.

## Project layout

```
src/rankguard/
  cli.py            Typer CLI: snapshot, diff, diff-snapshots
  models.py         PageSnapshot, SiteSnapshot, Finding, DiffContext
  urls.py           to_path(): URL -> site-relative path normalization
  diff.py           pairs pages, runs rules, applies label downgrades
  impact.py         traffic-based severity reweighting
  config.py         rankguard.yml loading + ignore_paths/ignore_rules
  snapshot/         capture.py (I/O: httpx, optional Playwright), parser.py (pure)
  rules/            one file per rule_id, auto-discovered by registry.py
  report/           markdown.py renders the PR-comment report
  llm/, agent/       Phase 6/7 stubs — not wired to any LLM yet
fixtures/
  site/             the Next.js fixture site
  regressions/      one dir per branch, each with expected.json
  traffic.csv       synthetic clicks/impressions per path
  paths.txt         every known fixture route (covers routes no crawl would find, e.g. a redirect)
scripts/
  fixture.py        worktree-based build/serve for every branch
  eval.py           the benchmark harness described above
action/action.yml   composite GitHub Action
.github/workflows/example.yml   example consumer workflow (reference only)
```

## Status

Phases 1-8 of `docs/PLAN.md` are complete (see `docs/TASKS.md` for the
checklist and `docs/PROGRESS.md` for the full session log). Phases 6-7
(LLM semantic judge, root-cause agent) are deliberately left as stubs — no
LLM API key is required to use RankGuard today, and those phases are meant
to be designed interactively with a human rather than built overnight.
