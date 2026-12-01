# RankGuard eval results

Generated: 2026-12-01T08:31:39.978648+00:00

| Branch | Expected | Hit | Missed | False positives |
|---|---|---|---|---|
| broken-internal-link | 1 | 1 | 0 | 0 |
| canonical-wrong-target | 1 | 1 | 0 | 0 |
| control-content-edit | 0 | 0 | 0 | 0 |
| control-intended-title | 1 | 1 | 0 | 0 |
| csr-only-body | 1 | 1 | 0 | 0 |
| h1-removed | 1 | 1 | 0 | 0 |
| hreflang-return-missing | 2 | 2 | 0 | 0 |
| jsonld-invalid | 1 | 1 | 0 | 0 |
| judge-content-boilerplate-trim | 1 | 1 | 0 | 0 |
| judge-content-substance-cut | 1 | 1 | 0 | 0 |
| judge-meta-rewrite-ok | 1 | 1 | 0 | 0 |
| judge-meta-wrong-product | 1 | 1 | 0 | 0 |
| judge-title-keyword-lost | 1 | 1 | 0 | 0 |
| judge-title-reworded | 1 | 1 | 0 | 0 |
| meta-description-removed | 1 | 1 | 0 | 0 |
| nav-drops-products | 1 | 1 | 0 | 0 |
| noindex-added | 1 | 1 | 0 | 0 |
| redirect-made-temporary | 1 | 1 | 0 | 0 |
| robots-txt-blocks-blog | 1 | 1 | 0 | 0 |
| status-code-regression | 1 | 1 | 0 | 0 |
| structured-data-removed | 1 | 1 | 0 | 0 |
| title-removed | 1 | 1 | 0 | 0 |

## Totals

- Recall: 22/22 (100%)
- Precision: 100%
- False positives: 0
- Original 16 branches only: recall 16/16 (100%), precision 100%, false positives 0

## LLM layer (Phase 6-7)

### Judge (groq/openai/gpt-oss-20b)

- Verdict accuracy: 6/6 (majority of 3 runs: 6/6)
- Consistency (3 runs agree): 100%
- Recall on the other branches with the judge on: 16/16
- Cost: 18 calls, 30696+2585 tokens, ~$0.0031, 45.7s

| Branch | Expected | Runs | Correct |
|---|---|---|---|
| judge-content-boilerplate-trim | info | info, info, info | yes |
| judge-content-substance-cut | warning or critical | warning, warning, warning | yes |
| judge-meta-rewrite-ok | info | info, info, info | yes |
| judge-meta-wrong-product | warning or critical | warning, warning, warning | yes |
| judge-title-keyword-lost | critical | critical, critical, critical | yes |
| judge-title-reworded | info | info, info, info | yes |
