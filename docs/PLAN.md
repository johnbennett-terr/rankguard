# RankGuard - Build Plan

Scope of the overnight run: Phases 1-5 and 8. Phases 6-7 (LLM) are designed
interactively later; only their interfaces are stubbed.

---

## Phase 1 - Fixture site and regression benchmark (finish + reconcile)

### 1a. Site content (on master)
Current site: home, /products (+ widget-a, widget-b), /blog (+ hello-world),
/about, /fr/about, robots, sitemap. Extend it to:

| Route | Requirement |
|---|---|
| all pages | title via template `%s | Acme Widgets`, meta description, absolute self canonical, exactly one H1 |
| `/` | links to every section in a shared header `<nav aria-label="Main">` |
| `/products/[slug]` | 4 products; `Product` JSON-LD with name, description, offers |
| `/blog/[slug]` | 6 posts, each 350-800 words of plausible text, server-rendered; `Article` JSON-LD with headline, datePublished, author |
| `/about` <-> `/fr/about` | reciprocal hreflang (`en`, `fr`, `x-default`) |
| `/docs/getting-started` | plain long-form page (~500 words) |
| `/old-products` | permanent (308/301) redirect to `/products` via next.config.js |
| `/robots.txt` | allow all, sitemap line |
| `/sitemap.xml` | every indexable URL, absolute on the production domain |

- One constant `SITE_URL = "https://fixture.rankguard.dev"` in `lib/site.js`;
  every canonical, hreflang and sitemap URL is built from it. Remove `example.com`.
- Content lives in `lib/data.js` (or `content/*.md` - your choice, keep it simple).

### 1b. Regression branches
Existing 8 branches must be rebased onto the new master. Each stays ONE commit
touching only what its regression needs. Existing:

| slug | rule_id | page | severity |
|---|---|---|---|
| title-removed | title_changed | / | critical |
| meta-description-removed | meta_description_changed | /products/widget-a | warning |
| noindex-added | robots_meta_changed | /blog | critical |
| canonical-wrong-target | canonical_changed | /products/widget-b | critical |
| h1-removed | heading_changed | /about | warning |
| broken-internal-link | internal_link_broken | / (the linking page) | critical |
| structured-data-removed | structured_data_changed | /products/widget-a | warning |
| status-code-regression | status_code_changed | /products/widget-b | critical |

New:

| slug | what the commit does | rule_id | page | severity |
|---|---|---|---|---|
| robots-txt-blocks-blog | robots.txt adds `Disallow: /blog/` | robots_txt_blocked | /blog/* | critical |
| redirect-made-temporary | /old-products becomes temporary (307/302) | redirect_changed | /old-products | warning |
| hreflang-return-missing | /fr/about drops its `en` alternate | hreflang_changed | /fr/about | warning |
| csr-only-body | one post's body rendered only client-side after mount (useEffect) | content_loss | that post | critical |
| jsonld-invalid | one post's Article JSON-LD becomes invalid JSON | structured_data_changed | that post | warning |
| nav-drops-products | header + footer stop linking /products | internal_links_lost | /products | warning |
| control-content-edit | rewrite two paragraphs of one post, same length +-10% | (none) | - | - |
| control-intended-title | change a product title; expected.json labels `["seo-change-intended"]` | title_changed | that product | info |

The two `control-*` branches measure false positives.

### 1c. expected.json schema (all 16)
```json
{
  "regression": "<slug>",
  "branch": "regression/<slug>",
  "description": "...",
  "labels": [],
  "expected_findings": [
    {"rule_id": "...", "page_path": "/x or glob /blog/*", "severity": "critical",
     "before": "...", "after": "...", "message": "..."}
  ],
  "culprit_files": ["fixtures/site/..."],
  "must_not_flag": ["/", "/about"]
}
```
- `expected_findings` may be empty only for control branches.
- `culprit_files` = files changed by the branch commit (ground truth for Phase 7).
- `must_not_flag` = 3-5 unrelated paths; any finding there is a false positive.
- `before`/`after` are informative only; the eval matches on rule_id + page_path + severity.

### 1d. scripts/fixture.py
- `prepare <variant>`: `git worktree add .work/<variant> <branch>` (baseline = master),
  `npm ci --prefer-offline` (or `npm install`) in its fixtures/site, `npm run build`.
  Skip steps already done (cache by commit sha in `.work/<variant>/.built`).
- `up <variant> [--port 3001]`: prepare if needed, start `next start` for baseline
  on 3000 and the variant on 3001, wait until both answer HTTP 200 on `/`.
- `down`: stop servers started by `up` (track PIDs in `.work/pids.json`).
- `check`: prepare every variant; report which fail.
- Windows-safe: subprocess with `shell=True` only where needed, `npm.cmd` on win32.
- `.work/` is gitignored.

---

## Phase 2 - Snapshots

### Models (extend models.py)
PageSnapshot gains: `redirect_chain: list[tuple[int, str]]`, `final_url`,
`x_robots_tag`, `h1s` (derived), `word_count_raw`, `word_count_rendered: int | None`,
`structured_data_errors: list[str]`, `internal_links` as normalized paths.
New `SiteSnapshot`: `base_url`, `robots_txt: str | None`, `sitemap_paths`,
`pages: dict[path, PageSnapshot]`, `captured_at`.
StructuredDataBlock: keep `schema_type`, `raw`; invalid JSON -> recorded in `structured_data_errors`.

### urls.py - host normalization
`to_path(url, known_hosts) -> str | None`: strips scheme+host when the host is the
base host, head host or production domain; normalizes trailing slash and drops
fragments; keeps query only if present. External URLs -> None. Heavily unit-tested.

### snapshot/capture.py (I/O)
- httpx client, `follow_redirects=False`; follow manually up to 5 hops to record the chain.
- URL discovery: sitemap.xml paths UNION BFS crawl of internal links from `/`
  (depth 3, max 200 pages). Optional `--paths file.txt`.
- Fetch robots.txt.
- Rendered HTML: only with `--render`, using Playwright if importable; else skip with a warning.
- Concurrency: asyncio with a semaphore of 8.

### snapshot/parser.py (pure)
`parse_page(html, headers, status, url, known_hosts) -> PageSnapshot` with selectolax:
title, meta description, canonical, robots meta, X-Robots-Tag header, hreflang map,
headings, JSON-LD blocks (+ errors), internal links, visible-text word count
(exclude script/style/noscript).

### CLI
`rankguard snapshot <url> -o snap.json [--render] [--paths file]`.

### Tests
Saved HTML files under tests/data/html/ covering each field, including invalid JSON-LD,
relative/absolute canonicals and both robots sources. Parser tests need no network.

---

## Phase 3 - Rules and diff

### DiffContext
`base: SiteSnapshot`, `head: SiteSnapshot`, `labels: set[str]`.
Cross-page rules (inlinks, robots.txt) read from ctx.

### diff_site(base, head, labels)
- Pair pages by normalized path. Path present only in base -> treat head as
  status 404-equivalent if head returns 404 when fetched, else "not discovered"
  (snapshot step must fetch every base path on head, so this is always known).
- Run every rule per pair; site-level rules once.
- Labels: if `seo-change-intended` is present, downgrade title/meta/heading findings to info.

### Rule catalogue (one file each in rules/)
| rule_id | fires when | default severity |
|---|---|---|
| status_code_changed | 2xx -> 4xx/5xx (critical); 2xx -> 3xx (warning) | critical |
| redirect_changed | redirect type permanent<->temporary, or target changed | warning |
| robots_meta_changed | noindex/nofollow added via meta or X-Robots-Tag | critical |
| robots_txt_blocked | a base-indexable path becomes disallowed for `*` or Googlebot | critical |
| canonical_changed | normalized canonical differs (missing counts) | critical if it now points elsewhere, warning if removed |
| title_changed | title removed or empty (critical); text changed (warning) | - |
| meta_description_changed | removed (warning); changed (info) | warning |
| heading_changed | H1 removed or count != 1 | warning |
| structured_data_changed | a schema type removed, JSON became invalid, or a required field removed (Product: name, offers; Article: headline, datePublished) | warning |
| hreflang_changed | an alternate removed, or reciprocity broken | warning |
| content_loss | raw word count drops > 50% (critical if > 70%); if rendered data exists, flag raw << rendered | critical |
| internal_link_broken | page links to a path that is 4xx on head | critical |
| internal_links_lost | inlinks to a page drop >= 80% vs base (site-level) | warning |

Each rule: unit tests with hand-built PageSnapshots (positive, negative, edge).

---

## Phase 4 - CLI, report, GitHub Action

- `rankguard diff --base URL --head URL [--labels a,b] [--traffic csv] [--config rankguard.yml]
  [--json out.json] [--md out.md] [--fail-on critical|warning|never]`.
  Snapshots both sides, diffs, prints a Rich table, writes JSON/Markdown.
  Exit code 1 if any finding meets `--fail-on` (default critical), else 0.
- `rankguard diff-snapshots base.json head.json ...` for offline use and tests.
- Markdown report: summary line, table grouped by severity (rule, page, before -> after,
  message), collapsible details. Max ~60 rows, then "N more in JSON".
- `rankguard.yml`: fail_on, ignore_paths (globs), ignore_rules, traffic thresholds.
- `action/action.yml` (composite): inputs base-url, head-url, fail-on, traffic-csv;
  installs uv, runs rankguard, posts the Markdown as a PR comment via `gh pr comment`
  (edit the previous RankGuard comment if present, marker `<!-- rankguard -->`).
- `.github/workflows/example.yml`: builds base (PR base sha) and head in the runner,
  serves both, runs the action. Cannot be executed locally; validate YAML only.

---

## Phase 5 - Impact weighting

- `fixtures/traffic.csv`: `path,clicks,impressions` for every fixture path, skewed
  (home and widget-a high, fr/about low). Generated by a tiny script, committed.
- `impact.py`: `adjust(findings, traffic, thresholds)`:
  - critical on a page with < `low_traffic_clicks` (default 10) -> warning
  - warning on a page with >= `high_traffic_clicks` (default 1000) -> critical
  - attach `clicks` to every finding; report sorts by severity then clicks.
- Missing traffic for a path = no adjustment.
- The eval runs WITHOUT traffic by default so expected severities stay stable;
  a separate test covers impact adjustments.

---

## Phase 6 - LLM semantic judge (NOT overnight; design with the human)
Stub only: `llm/judge.py` exposes `judge(finding, before_page, after_page) -> Finding | None`
returning the input unchanged. Provider: Mistral.

## Phase 7 - Root-cause agent (NOT overnight)
Stub only: `agent/root_cause.py` exposes `explain(finding, repo_path, diff_text) -> RootCause`
(pydantic: suspected_files, explanation, patch: str | None). Returns empty for now.

---

## Phase 8 - Eval harness

`scripts/eval.py`:
1. `fixture.py prepare` for master and every regression branch.
2. Start baseline once on :3000. For each branch: start on :3001, run
   `rankguard diff` in-process with labels from expected.json, stop the server.
3. Match: an expected finding is hit if a finding has the same rule_id,
   a page_path matching (glob allowed) and the same severity.
4. Metrics: per-branch hit/miss; overall recall; false positives = findings on
   must_not_flag paths + any non-info finding on control-content-edit;
   precision = expected hits / all non-info findings.
5. Write `docs/eval-results.md` (table + totals + timestamp) and `.work/eval.json`.
6. `tests/test_fixtures_eval.py` keeps the schema test; the live eval stays
   behind `-m live` so plain `pytest` needs no servers.

Target: recall 100% on the 14 non-control branches, 0 false positives.
