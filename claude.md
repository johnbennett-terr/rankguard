# RankGuard

SEO regression detector for pull requests. Compares a production site with a
preview deployment, finds SEO-breaking changes, weights them by traffic, and
reports on the PR.

## Architecture principles
- Deterministic rules first; LLM only for semantic judgment and root-cause.
- Every rule is a pure function: (before: PageSnapshot, after: PageSnapshot) -> list[Finding].
- The tool must work without an LLM API key (LLM features behind --llm).
- No hosted components in MVP: CLI + GitHub Action.

## Layout
src/rankguard/{cli.py, snapshot/, rules/, diff.py, report/, llm/, agent/}
fixtures/site/        Next.js fixture site
fixtures/regressions/ one dir per injected bug with expected.json
tests/

## Commands
- uv run pytest
- uv run ruff check . && uv run ruff format .
- make eval     # runs benchmark over all fixture regressions

## Conventions
- Pydantic v2 models, type hints everywhere, no bare excepts.
- New rule = new file in rules/ + unit test + fixture case.
- Never weaken a test to make it pass; ask first.

## Status
- [ ] Phase 1 fixture  - [ ] Phase 2 snapshot  - [ ] Phase 3 rules
- [ ] Phase 4 action   - [ ] Phase 5 impact    - [ ] Phase 6 LLM judge
- [ ] Phase 7 agent    - [ ] Phase 8 eval