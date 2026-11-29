# Task list

## How to work this list (overnight protocol)
1. Read claude.md, then this file. Pick the FIRST unchecked task whose
   dependencies are done and that is not marked BLOCKED.
2. Do it, run its Done check, commit as `T<id>: <summary>`, tick the box here
   (same commit), and append one line to docs/PROGRESS.md.
3. If the Done check still fails after 3 genuine fix attempts, or it needs network
   that is not working: mark it `BLOCKED: <reason>` here, log it in PROGRESS.md,
   restore a clean working tree (stash or revert your partial work), move on.
4. Never ask the human for input during the run; record questions in PROGRESS.md.
5. Stop when every remaining task is done or blocked. Final step: write a session
   summary at the top of PROGRESS.md (what works, what is blocked, eval numbers).

Specs for every task are in docs/PLAN.md.

---

## Phase 0 - Hygiene
- [ ] **T0.1** Remove the leaked key from history. `.gitignore` already has the
  key line deleted in the working tree. Add `.env`, `.env.*`, `!.env.example`,
  `.work/` to .gitignore, then `git add .gitignore` and
  `git commit --amend --no-edit` (HEAD of master, 8b6209b, is the only commit
  containing the key). Add `.env.example` with `MISTRAL_API_KEY=` in a new commit.
  *Done:* `git log --all -p | grep -c mstrl_` prints 0.
- [ ] **T0.2** Toolchain. `uv python pin 3.12`, delete/recreate `.venv` via `uv sync`.
  pyproject: replace optional `anthropic` with `mistralai`; add `python-dotenv`,
  `pyyaml`; dev: `pytest-asyncio`, `respx`. Optional extra `render = ["playwright"]`.
  *Done:* `uv run python --version` is 3.12.x and `uv run pytest` passes.
- [ ] **T0.3** Fixture deps. `npm install` in fixtures/site, commit package-lock.json.
  *Done:* `npm run build` succeeds in fixtures/site.

## Phase 1 - Fixtures (PLAN 1a-1d)
- [ ] **T1.1** Site content per PLAN 1a on master (SITE_URL constant, header nav,
  4 products, 6 posts with Article JSON-LD, docs page, hreflang pair, /old-products redirect).
  *Done:* build succeeds; with `next start`, every route in the 1a table returns 200
  (redirect route returns 308/301) - verify with a small httpx script, not by eye.
- [ ] **T1.2** Rebase the 8 existing regression branches onto new master. Resolve
  conflicts keeping each regression's intent; each branch stays one commit.
  *Done:* for each branch, `git rev-list --count master..<branch>` is 1 and
  `git diff --stat master <branch>` touches only the intended file(s).
- [ ] **T1.3** Create the 8 new branches from PLAN 1b (6 regressions + 2 controls).
  *Done:* same check as T1.2 for each.
- [ ] **T1.4** expected.json for the 8 new branches; add `labels`, `culprit_files`,
  `must_not_flag` to the 8 existing ones (paths may have changed after T1.1 - fix them).
  Update the schema test in tests/test_fixtures_eval.py for the new fields
  (empty expected_findings allowed only when slug starts with `control-`).
  `culprit_files` must equal `git diff --name-only master <branch>`; add a test for that.
  *Done:* `uv run pytest` passes.
- [ ] **T1.5** scripts/fixture.py (prepare / up / down / check) per PLAN 1d.
  *Done:* `uv run python scripts/fixture.py check` builds all 17 variants;
  `up title-removed` serves both ports; `down` frees them.

## Phase 2 - Snapshots (PLAN Phase 2)
- [ ] **T2.1** models.py extensions + urls.py with unit tests (>= 15 cases for to_path).
  *Done:* pytest passes.
- [ ] **T2.2** parser.py + saved HTML test files + tests for every field.
  *Done:* pytest passes; no network used in tests.
- [ ] **T2.3** capture.py (redirect chains, discovery, robots.txt, concurrency) with
  respx-mocked tests. `--render` path only if playwright imports; otherwise warn.
  *Done:* pytest passes; against a running baseline (`fixture.py up` any variant),
  `uv run rankguard snapshot http://localhost:3000 -o .work/base.json` lists every
  route from PLAN 1a with the right status codes.

## Phase 3 - Rules (PLAN Phase 3)
- [ ] **T3.1** DiffContext + diff_site pairing + label downgrade + registry auto-discovery.
- [ ] **T3.2** Page rules: status_code_changed, redirect_changed, robots_meta_changed,
  canonical_changed, title_changed, meta_description_changed, heading_changed.
- [ ] **T3.3** Page rules: structured_data_changed, hreflang_changed, content_loss.
- [ ] **T3.4** Site rules: robots_txt_blocked, internal_link_broken, internal_links_lost.
  *Done (each):* every rule has positive, negative and edge-case tests; pytest passes.

## Phase 4 - CLI, report, Action (PLAN Phase 4)
- [ ] **T4.1** `rankguard diff` and `diff-snapshots`, exit codes, rankguard.yml config.
- [ ] **T4.2** Markdown + JSON reports with golden-file tests.
- [ ] **T4.3** action/action.yml + .github/workflows/example.yml (validate YAML loads).
  *Done:* against `fixture.py up noindex-added`, `rankguard diff` reports
  robots_meta_changed on /blog as critical and exits 1; against `up control-content-edit`
  it exits 0.

## Phase 5 - Impact (PLAN Phase 5)
- [ ] **T5.1** fixtures/traffic.csv + impact.py + `--traffic` flag + tests.

## Phase 6/7 - Stubs only
- [ ] **T6.1** Stub interfaces for llm/judge.py and agent/root_cause.py per PLAN, with
  one test each. Do NOT call any LLM API.

## Phase 8 - Eval (PLAN Phase 8)
- [ ] **T8.1** scripts/eval.py + `-m live` test + docs/eval-results.md.
  *Done:* script runs end to end over all 16 branches and writes the results file.
- [ ] **T8.2** Fix detection gaps the eval reveals - in rules/snapshot code only,
  never by editing expected.json. Rerun eval. Record final recall / FP in PROGRESS.md.
  Anything still failing goes to PROGRESS.md "Questions" with your diagnosis.

## Final
- [ ] **T9.1** `uv run ruff check .` and `uv run ruff format --check .` clean; README.md
  with what RankGuard is, quickstart (PowerShell), and the eval table. Update the
  session summary in PROGRESS.md.
